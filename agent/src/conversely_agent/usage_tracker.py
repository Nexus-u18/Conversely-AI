"""Lightweight local API credit and resource usage tracker.

Tracks requests, estimated tokens, STT audio seconds, TTS characters, and
LiveKit session seconds without ever sending extra network requests or
storing transcript content.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ProviderUsage:
    requests: int = 0
    failures: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    audio_seconds: float = 0.0
    characters: int = 0
    cache_hits: int = 0
    session_seconds: float = 0.0


@dataclass
class UsageSnapshot:
    updated_at_epoch: float = field(default_factory=time.time)
    groq: ProviderUsage = field(default_factory=ProviderUsage)
    gemini: ProviderUsage = field(default_factory=ProviderUsage)
    sarvam_stt: ProviderUsage = field(default_factory=ProviderUsage)
    sarvam_tts: ProviderUsage = field(default_factory=ProviderUsage)
    livekit: ProviderUsage = field(default_factory=ProviderUsage)


class UsageTracker:
    """Thread-safe persistent JSON usage tracker."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._data = UsageSnapshot()
        if path and path.exists():
            self._load()

    def _load(self) -> None:
        if not self._path:
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._data = UsageSnapshot(
                updated_at_epoch=float(raw.get("updated_at_epoch", time.time())),
                groq=ProviderUsage(**raw.get("groq", {})),
                gemini=ProviderUsage(**raw.get("gemini", {})),
                sarvam_stt=ProviderUsage(**raw.get("sarvam_stt", {})),
                sarvam_tts=ProviderUsage(**raw.get("sarvam_tts", {})),
                livekit=ProviderUsage(**raw.get("livekit", {})),
            )
        except Exception:
            # Corrupted tracker file should never crash the live voice agent.
            self._data = UsageSnapshot()

    def _save(self) -> None:
        if not self._path:
            return
        self._data.updated_at_epoch = time.time()
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(
                json.dumps(asdict(self._data), indent=2, sort_keys=True),
                encoding="utf-8",
            )
        except Exception:
            pass

    def record_llm(
        self,
        provider: str,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        failed: bool = False,
    ) -> None:
        with self._lock:
            bucket = getattr(self._data, provider, None)
            if not isinstance(bucket, ProviderUsage):
                return
            bucket.requests += 1
            if failed:
                bucket.failures += 1
            bucket.input_tokens += max(0, int(input_tokens))
            bucket.output_tokens += max(0, int(output_tokens))
            self._save()

    def record_stt(self, *, audio_seconds: float, failed: bool = False) -> None:
        with self._lock:
            self._data.sarvam_stt.requests += 1
            if failed:
                self._data.sarvam_stt.failures += 1
            self._data.sarvam_stt.audio_seconds += max(0.0, float(audio_seconds))
            self._save()

    def record_tts(
        self,
        *,
        characters: int,
        cache_hit: bool = False,
        failed: bool = False,
    ) -> None:
        with self._lock:
            if cache_hit:
                self._data.sarvam_tts.cache_hits += 1
                self._save()
                return
            self._data.sarvam_tts.requests += 1
            if failed:
                self._data.sarvam_tts.failures += 1
            self._data.sarvam_tts.characters += max(0, int(characters))
            self._save()

    def record_livekit_session(self, *, session_seconds: float) -> None:
        with self._lock:
            self._data.livekit.requests += 1
            self._data.livekit.session_seconds += max(0.0, float(session_seconds))
            self._save()

    def summary(self) -> dict[str, Any]:
        """Return a serializable snapshot with estimated INR/quota hints."""
        with self._lock:
            snap = asdict(self._data)
        stt_min = self._data.sarvam_stt.audio_seconds / 60.0
        tts_kchars = self._data.sarvam_tts.characters / 1000.0
        snap["estimates"] = {
            "sarvam_stt_minutes": round(stt_min, 3),
            "sarvam_stt_est_inr_payg": round(stt_min * 0.49, 4),
            "sarvam_tts_kchars": round(tts_kchars, 3),
            "sarvam_tts_est_inr_flash_payg": round(tts_kchars * 2.0, 4),
            "livekit_session_minutes": round(self._data.livekit.session_seconds / 60.0, 3),
            "livekit_build_plan_1000min_pct": round(
                (self._data.livekit.session_seconds / 60.0) / 1000.0 * 100.0, 4
            ),
        }
        return snap
