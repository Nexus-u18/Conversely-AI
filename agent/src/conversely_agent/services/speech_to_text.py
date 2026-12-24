"""Sarvam streaming STT wrapper plus acoustic echo/self-loop suppression."""

from __future__ import annotations

import logging
import re
import time
from collections import deque

from livekit.plugins import sarvam

from conversely_agent.config import Settings
from conversely_agent.usage_tracker import UsageTracker

logger = logging.getLogger(__name__)

_NORM_RE = re.compile(r"[^\w\s\u0900-\u097f]+")


def _tokenize_for_echo(text: str) -> set[str]:
    clean = _NORM_RE.sub(" ", (text or "").lower())
    return {tok for tok in clean.split() if len(tok) >= 2}


class AcousticEchoGuard:
    """Suppresses transcripts that likely leaked from the agent's own TTS playback.

    Protects same-room speaker/mic demos and speakerphone acoustic bleed:
    - Tracks when TTS playback is active + a configurable tail cooldown window.
    - Compares incoming STT text against recently spoken approved replies.
    """

    def __init__(self, cooldown_ms: int = 450) -> None:
        self._cooldown_seconds = max(0.0, cooldown_ms / 1000.0)
        self._speaking_active = False
        self._last_speech_ended_at: float = 0.0
        self._recent_spoken: deque[tuple[float, str, set[str]]] = deque(maxlen=5)

    def mark_speaking_started(self, text: str) -> None:
        self._speaking_active = True
        self._recent_spoken.append((time.monotonic(), text.lower().strip(), _tokenize_for_echo(text)))

    def mark_speaking_finished(self) -> None:
        self._speaking_active = False
        self._last_speech_ended_at = time.monotonic()

    @property
    def is_within_gate(self) -> bool:
        if self._speaking_active:
            return True
        if self._last_speech_ended_at == 0.0:
            return False
        return (time.monotonic() - self._last_speech_ended_at) <= self._cooldown_seconds

    def is_probable_echo(self, transcript_text: str) -> bool:
        """Return True if transcript closely matches a reply just spoken by the agent."""
        raw = (transcript_text or "").strip().lower()
        if not raw:
            return False
        in_window = self.is_within_gate
        now = time.monotonic()
        tokens = _tokenize_for_echo(raw)
        if not tokens:
            return False

        for spoken_at, spoken_text, spoken_tokens in self._recent_spoken:
            age = now - spoken_at
            # Ignore matches older than 8 seconds
            if age > 8.0 or not spoken_tokens:
                continue
            overlap = len(tokens & spoken_tokens) / max(1, len(tokens))
            # Strict inside speaking gate/cooldown; higher bar slightly after
            if in_window and (raw in spoken_text or overlap >= 0.55):
                return True
            if age <= 4.0 and overlap >= 0.80 and len(tokens) >= 2:
                return True
        return False


def resolve_stt_mode(language: str) -> tuple[str, str]:
    """Return (language_code, mode) tuned for Sarvam saaras:v4.

    Note: In Sarvam STTRealtime, mode='codemix' formats final transcripts
    with native script + English words preserved. Interim partials stay plain.
    """
    lang = (language or "en-IN").strip()
    low = lang.lower()
    if "hinglish" in low or low == "auto":
        return ("auto", "codemix")
    if low.startswith("hi"):
        return ("hi-IN", "codemix")
    return ("en-IN", "transcribe")


def create_sarvam_stt(
    settings: Settings,
    *,
    language: str = "en-IN",
    usage_tracker: UsageTracker | None = None,
) -> sarvam.STTRealtime:
    """Create a configured Sarvam streaming STT instance."""
    lang_code, mode = resolve_stt_mode(language)
    logger.info(
        "Initializing Sarvam STTRealtime (model=%s, language=%s, mode=%s, sample_rate=16000)",
        settings.sarvam_stt_model,
        lang_code,
        mode,
    )
    _ = usage_tracker  # Tracked at session/stream level
    return sarvam.STTRealtime(
        model=settings.sarvam_stt_model,
        language=lang_code,
        mode=mode,
        stream_type="fast",
        endpointing="vad",
        encoding="linear16",
        sample_rate=16000,
        api_key=settings.sarvam_api_key.get_secret_value(),
    )
