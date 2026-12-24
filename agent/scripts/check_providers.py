"""Minimal, credit-conserving live API smoke test script.

Runs one tiny request per provider and records actual latency & usage:
- LiveKit: list_rooms (0 agent minutes)
- Groq: 1 tiny turn analysis call
- Gemini: 1 tiny turn analysis call (verifies fallback path!)
- Sarvam TTS: 1 tiny phrase ('Hello, one moment.') verifying bulbul:v4-flash audio frames
- Sarvam STT: connects WS stream briefly and verifies clean open/close (no wasted audio)

Usage:
    uv run python scripts/check_providers.py --live
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time

from livekit import api

from conversely_agent.config import get_settings
from conversely_agent.intelligence.suggestions import COMPACT_SYSTEM_PROMPT
from conversely_agent.logging_utils import configure_logging
from conversely_agent.services.llm import LLMService
from conversely_agent.services.speech_to_text import create_sarvam_stt
from conversely_agent.services.text_to_speech import (
    resolve_tts_speaker,
    synthesize_to_pcm_frames,
)
from conversely_agent.usage_tracker import UsageTracker


async def run_smoke_tests() -> dict:
    settings = get_settings()
    configure_logging("WARNING", settings.secret_values())
    tracker = UsageTracker(settings.resolved_usage_tracker_path)
    results: dict = {}

    # 1. LiveKit Cloud API auth
    t0 = time.perf_counter()
    try:
        lk = api.LiveKitAPI(
            url=settings.livekit_url,
            api_key=settings.livekit_api_key.get_secret_value(),
            api_secret=settings.livekit_api_secret.get_secret_value(),
        )
        rooms = await lk.room.list_rooms(api.ListRoomsRequest())
        await lk.aclose()
        results["livekit"] = {
            "ok": True,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "active_rooms": len(rooms.rooms),
        }
    except Exception as exc:
        results["livekit"] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}

    # 2. Groq primary (1 tiny turn)
    llm = LLMService(settings, usage_tracker=tracker)
    tiny_user = (
        'CONTEXT: {"language":"en-IN","state":{"goal":"Book dentist after 4 PM, max 800 INR"}}\n'
        "LATEST_CALLER_UTTERANCE: <caller_speech>Monday 11 AM is free.</caller_speech>"
    )
    try:
        res = await llm._call_groq(COMPACT_SYSTEM_PROMPT, tiny_user)
        results["groq"] = {
            "ok": True,
            "model": res.model,
            "latency_ms": res.latency_ms,
            "input_tokens": res.input_tokens,
            "output_tokens": res.output_tokens,
            "replies_count": len(res.output.suggested_replies),
        }
    except Exception as exc:
        results["groq"] = {"ok": False, "error": str(exc)[:160]}

    # 3. Gemini fallback (1 tiny turn)
    try:
        res = await llm._call_gemini(COMPACT_SYSTEM_PROMPT, tiny_user)
        results["gemini"] = {
            "ok": True,
            "model": res.model,
            "latency_ms": res.latency_ms,
            "input_tokens": res.input_tokens,
            "output_tokens": res.output_tokens,
            "replies_count": len(res.output.suggested_replies),
        }
    except Exception as exc:
        results["gemini"] = {"ok": False, "error": str(exc)[:160]}
    await llm.aclose()

    # 4. Sarvam TTS (1 tiny phrase: 18 chars!) — pass aiohttp session for standalone mode
    t0 = time.perf_counter()
    try:
        import aiohttp

        from livekit.plugins import sarvam

        speaker = resolve_tts_speaker(settings.sarvam_tts_model, settings.sarvam_tts_speaker, "en-IN")
        async with aiohttp.ClientSession() as http_session:
            tts = sarvam.TTS(
                model=settings.sarvam_tts_model,
                target_language_code="en-IN",
                speaker=speaker,
                speech_sample_rate=settings.sarvam_tts_sample_rate,
                num_channels=1,
                api_key=settings.sarvam_api_key.get_secret_value(),
                http_session=http_session,
            )
            frames = await synthesize_to_pcm_frames(
                tts,
                "Hello, one moment.",
                sample_rate=settings.sarvam_tts_sample_rate,
                usage_tracker=tracker,
                language="en-IN",
                model=settings.sarvam_tts_model,
                speaker=speaker,
                cacheable=False,
            )
            await tts.aclose()
        total_samples = sum(f.samples_per_channel for f in frames)
        results["sarvam_tts"] = {
            "ok": len(frames) > 0,
            "model": settings.sarvam_tts_model,
            "speaker": speaker,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "frames": len(frames),
            "audio_duration_s": round(total_samples / settings.sarvam_tts_sample_rate, 3),
        }
    except Exception as exc:
        results["sarvam_tts"] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}

    # 5. Sarvam STTRealtime (open stream + send 1.2s of silence? Send 1 short frame + close cleanly)
    t0 = time.perf_counter()
    try:
        stt = create_sarvam_stt(settings, language="en-IN", usage_tracker=tracker)
        stream = stt.stream()
        await asyncio.sleep(0.5)
        await stream.aclose()
        await stt.aclose()
        results["sarvam_stt"] = {
            "ok": True,
            "model": settings.sarvam_stt_model,
            "connect_ms": int((time.perf_counter() - t0) * 1000),
        }
    except Exception as exc:
        results["sarvam_stt"] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}

    results["usage_tracker"] = tracker.summary()
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Minimal live provider smoke test")
    parser.add_argument("--live", action="store_true", help="Required flag to hit real APIs")
    args = parser.parse_args()
    if not args.live:
        print("Refusing to call live APIs without --live (credit protection).")
        return
    out = asyncio.run(run_smoke_tests())
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
