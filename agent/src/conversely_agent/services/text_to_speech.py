"""Sarvam TTS wrapper with safe speaker mapping and fixed-phrase PCM caching.

Optimizations:
- Never synthesizes suggestions — ONLY called after explicit user approval.
- Caches reusable, non-sensitive fixed accessibility phrases locally as raw PCM
  to cut latency AND save Sarvam TTS character credits.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from livekit import rtc
from livekit.plugins import sarvam

from conversely_agent.config import Settings
from conversely_agent.usage_tracker import UsageTracker

logger = logging.getLogger(__name__)

# Validated fallback speakers per model family (verified against live Sarvam API)
DEFAULT_SPEAKER_BY_MODEL = {
    "bulbul:v4-flash": "shubh_enhi_companion",
    "bulbul:v3": "shubh",
}

V4_SPEAKER_BY_LANG = {
    "hi-in": "shubh_enhi_companion",
    "en-in": "shubh_enhi_companion",
}


def resolve_tts_speaker(model: str, configured_speaker: str, language: str = "en-IN") -> str:
    """Guard against incompatible model/speaker pairings (e.g. 'shubh' on bulbul:v4-flash)."""
    m = (model or "bulbul:v4-flash").strip().lower()
    spk = (configured_speaker or "").strip()
    if m == "bulbul:v4-flash":
        if not spk or "_" not in spk:
            return V4_SPEAKER_BY_LANG.get(language.lower(), DEFAULT_SPEAKER_BY_MODEL[m])
        return spk
    # bulbul:v3 expects short speaker names (no _en_ / _hi_ suffixes)
    if not spk or "_" in spk:
        return DEFAULT_SPEAKER_BY_MODEL.get(m, "shubh")
    return spk


def create_sarvam_tts(
    settings: Settings,
    *,
    language: str = "en-IN",
    model_override: str | None = None,
) -> sarvam.TTS:
    """Create a configured Sarvam TTS client matching target LiveKit AudioSource rate."""
    model = model_override or settings.sarvam_tts_model
    lang_code = "hi-IN" if language.lower().startswith("hi") else "en-IN"
    speaker = resolve_tts_speaker(model, settings.sarvam_tts_speaker, lang_code)
    logger.info(
        "Initializing Sarvam TTS (model=%s, speaker=%s, lang=%s, sample_rate=%d)",
        model,
        speaker,
        lang_code,
        settings.sarvam_tts_sample_rate,
    )
    return sarvam.TTS(
        model=model,
        target_language_code=lang_code,
        speaker=speaker,
        speech_sample_rate=settings.sarvam_tts_sample_rate,
        num_channels=1,
        api_key=settings.sarvam_api_key.get_secret_value(),
    )


class FixedPhraseTTSCache:
    """Lightweight disk + memory cache for reusable fixed accessibility phrases."""

    def __init__(
        self,
        cache_dir: Path | None,
        *,
        enabled: bool = True,
        sample_rate: int = 22050,
    ) -> None:
        self._dir = cache_dir
        self._enabled = enabled and cache_dir is not None
        self._sample_rate = sample_rate
        self._memory: dict[str, bytes] = {}
        if self._enabled and self._dir:
            self._dir.mkdir(parents=True, exist_ok=True)

    def _key(self, text: str, language: str, model: str, speaker: str) -> str:
        raw = f"{model}|{speaker}|{language}|{self._sample_rate}|{text.strip().lower()}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def get_pcm(self, text: str, language: str, model: str, speaker: str) -> bytes | None:
        if not self._enabled:
            return None
        key = self._key(text, language, model, speaker)
        if key in self._memory:
            return self._memory[key]
        if self._dir:
            path = self._dir / f"{key}.pcm"
            if path.exists():
                data = path.read_bytes()
                self._memory[key] = data
                return data
        return None

    def put_pcm(self, text: str, language: str, model: str, speaker: str, pcm_bytes: bytes) -> None:
        if not self._enabled or not pcm_bytes:
            return
        key = self._key(text, language, model, speaker)
        self._memory[key] = pcm_bytes
        if self._dir:
            try:
                (self._dir / f"{key}.pcm").write_bytes(pcm_bytes)
            except Exception as exc:
                logger.warning("Failed to persist TTS cache entry: %s", exc)


async def synthesize_to_pcm_frames(
    tts: sarvam.TTS,
    text: str,
    *,
    sample_rate: int,
    usage_tracker: UsageTracker | None = None,
    cache: FixedPhraseTTSCache | None = None,
    language: str = "en-IN",
    model: str = "bulbul:v4-flash",
    speaker: str = "shubh_enhi_companion",
    cacheable: bool = False,
) -> list[rtc.AudioFrame]:
    """Synthesize approved reply text into LiveKit AudioFrames (with optional caching)."""
    if cacheable and cache is not None:
        cached = cache.get_pcm(text, language, model, speaker)
        if cached:
            if usage_tracker:
                usage_tracker.record_tts(characters=len(text), cache_hit=True)
            return _pcm_bytes_to_frames(cached, sample_rate=sample_rate)

    frames: list[rtc.AudioFrame] = []
    pcm_chunks: list[bytes] = []
    try:
        async with tts.synthesize(text) as stream:
            async for chunk in stream:
                frame = chunk.frame
                frames.append(frame)
                if cacheable:
                    pcm_chunks.append(bytes(frame.data))
        if not frames or not any(frame.samples_per_channel for frame in frames):
            raise ValueError("No audio received from speech provider")
        if any(frame.sample_rate != sample_rate or frame.num_channels != 1 for frame in frames):
            raise ValueError("Unexpected speech audio format")
        if usage_tracker:
            usage_tracker.record_tts(characters=len(text), cache_hit=False)
        if cacheable and cache is not None and pcm_chunks:
            cache.put_pcm(text, language, model, speaker, b"".join(pcm_chunks))
        return frames
    except Exception:
        if usage_tracker:
            usage_tracker.record_tts(characters=len(text), failed=True)
        raise


def _pcm_bytes_to_frames(
    pcm: bytes,
    *,
    sample_rate: int,
    num_channels: int = 1,
    frame_duration_ms: int = 20,
) -> list[rtc.AudioFrame]:
    """Slice raw int16 PCM bytes into 20ms LiveKit AudioFrames."""
    samples_per_frame = int(sample_rate * frame_duration_ms / 1000)
    bytes_per_frame = samples_per_frame * num_channels * 2
    frames: list[rtc.AudioFrame] = []
    for offset in range(0, len(pcm), bytes_per_frame):
        chunk = pcm[offset : offset + bytes_per_frame]
        if len(chunk) < bytes_per_frame:
            if not chunk:
                continue
            chunk = chunk + b"\x00" * (bytes_per_frame - len(chunk))
        frames.append(
            rtc.AudioFrame(
                data=chunk,
                sample_rate=sample_rate,
                num_channels=num_channels,
                samples_per_channel=samples_per_frame,
            )
        )
    return frames
