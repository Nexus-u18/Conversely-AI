"""Offline tests for echo guard, Sarvam helpers, TTS cache, metadata, and usage tracker."""

from __future__ import annotations

from pathlib import Path

import pytest

from conversely_agent.services.livekit_service import parse_dispatch_metadata
from conversely_agent.services.speech_to_text import AcousticEchoGuard, resolve_stt_mode
from conversely_agent.services.text_to_speech import FixedPhraseTTSCache, resolve_tts_speaker
from conversely_agent.usage_tracker import UsageTracker


def test_acoustic_echo_guard_suppresses_recent_spoken_reply() -> None:
    guard = AcousticEchoGuard(cooldown_ms=500)
    guard.mark_speaking_started("Could I get an appointment after 4 PM?")
    assert guard.is_probable_echo("appointment after 4 pm") is True
    assert guard.is_probable_echo("Saturday is completely booked") is False
    guard.mark_speaking_finished()
    assert guard.is_within_gate is True
    assert guard.is_probable_echo("Could I get an appointment after 4 PM") is True


def test_resolve_stt_mode_languages() -> None:
    assert resolve_stt_mode("en-IN") == ("en-IN", "transcribe")
    assert resolve_stt_mode("hi-IN") == ("hi-IN", "codemix")
    assert resolve_stt_mode("hinglish") == ("auto", "codemix")
    assert resolve_stt_mode("auto") == ("auto", "codemix")


def test_resolve_tts_speaker_guards_model_compatibility() -> None:
    assert resolve_tts_speaker("bulbul:v4-flash", "shubh", "en-IN") == "shubh_enhi_companion"
    assert resolve_tts_speaker("bulbul:v4-flash", "simran_en_conversation", "en-IN") == "simran_en_conversation"
    assert resolve_tts_speaker("bulbul:v3", "shubh_enhi_companion", "en-IN") == "shubh"
    assert resolve_tts_speaker("bulbul:v3", "priya", "en-IN") == "priya"


def test_fixed_phrase_tts_cache_roundtrip(tmp_path: Path) -> None:
    cache = FixedPhraseTTSCache(tmp_path, enabled=True, sample_rate=22050)
    assert cache.get_pcm("Please repeat that.", "en-IN", "bulbul:v4-flash", "shubh_enhi_companion") is None
    cache.put_pcm("Please repeat that.", "en-IN", "bulbul:v4-flash", "shubh_enhi_companion", b"\x01\x02\x03\x04")
    # Reload fresh instance to confirm disk persistence
    cache2 = FixedPhraseTTSCache(tmp_path, enabled=True, sample_rate=22050)
    assert cache2.get_pcm("Please repeat that.", "en-IN", "bulbul:v4-flash", "shubh_enhi_companion") == b"\x01\x02\x03\x04"


def test_parse_dispatch_metadata_validation() -> None:
    valid = parse_dispatch_metadata(
        '{"call_id":"c1","assisted_user_identity":"assisted:1","regular_user_identity":"regular:2","goal_text":"Book dentist"}'
    )
    assert valid.call_id == "c1"
    assert valid.language == "en-IN"

    with pytest.raises(ValueError):
        parse_dispatch_metadata("")
    with pytest.raises(ValueError):
        parse_dispatch_metadata("{not-json")


def test_usage_tracker_persists_and_estimates(tmp_path: Path) -> None:
    path = tmp_path / "usage.json"
    tracker = UsageTracker(path)
    tracker.record_llm("groq", input_tokens=200, output_tokens=80)
    tracker.record_stt(audio_seconds=30.0)
    tracker.record_tts(characters=100, cache_hit=False)
    tracker.record_tts(characters=20, cache_hit=True)
    tracker.record_livekit_session(session_seconds=60.0)

    reloaded = UsageTracker(path)
    summary = reloaded.summary()
    assert summary["groq"]["requests"] == 1
    assert summary["groq"]["input_tokens"] == 200
    assert summary["sarvam_tts"]["cache_hits"] == 1
    assert summary["estimates"]["sarvam_stt_minutes"] == 0.5
    assert summary["estimates"]["livekit_session_minutes"] == 1.0
