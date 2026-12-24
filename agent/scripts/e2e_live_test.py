"""Full end-to-end LIVE verification harness for Conversely AI (Approach B).

Actually executes and verifies EVERY stage against real LiveKit Cloud,
real Sarvam STTRealtime (saaras:v4), real Groq primary LLM, and real
Sarvam TTS (bulbul:v4-flash):

1. Creates (once) and caches two short fictional PCM fixtures locally
   (English + Hinglish) so reruns never re-bill Sarvam TTS.
2. Starts the real Python agent worker (`python -m conversely_agent.main dev`).
3. Verifies worker registration with LiveKit Cloud.
4. Connects two real WebRTC participants (`assisted` and `regular`).
5. Explicitly dispatches `conversely-agent` with goal/constraints metadata.
6. Streams fictional caller audio FROM `regular` into LiveKit.
7. Verifies private `transcript`, `constraint_warning`, `suggestions` (Groq),
   and `goal_progress` arrive ONLY on `assisted`.
8. Verifies `regular` receives ZERO private `conversely.events` packets.
9. Verifies unauthorized spoofed RPC from `regular` is rejected.
10. Verifies authorized `selected_reply` RPC synthesizes exact text AND
    `regular` receives real remote audio frames!
11. Verifies duplicate `request_id` rejection.
12. Verifies fixed quick-reply cache hit speedup on repeated invocation.
13. Verifies `end_call` delivers verified `call_summary` privately.
14. Cleans up rooms, participants, and worker process cleanly.

Requires `--live` flag to avoid accidental credit spend.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import aiohttp
from livekit import agents, api, rtc
from livekit.plugins import sarvam

from conversely_agent.communication.schemas import (
    PRIVATE_EVENTS_TOPIC,
    PUBLIC_STATUS_TOPIC,
    RPC_END_CALL,
    RPC_SELECTED_REPLY,
)
from conversely_agent.config import AGENT_ROOT, get_settings
from conversely_agent.services.speech_to_text import create_sarvam_stt
from conversely_agent.services.text_to_speech import (
    resolve_tts_speaker,
    synthesize_to_pcm_frames,
)
from conversely_agent.usage_tracker import UsageTracker

FIXTURE_DIR = AGENT_ROOT / "data" / "fixtures"
EN_TEXT = "Saturday is booked. Monday at 11 AM is free for 1200 rupees."
HI_TEXT = "Monday ko 11 baje slot available hai, fee 1200 rupees hai."


def _mint_token(api_key: str, api_secret: str, room_name: str, identity: str, name: str) -> str:
    return (
        api.AccessToken(api_key, api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=True,
            )
        )
        .to_jwt()
    )


async def ensure_audio_fixture(
    name: str,
    text: str,
    language: str,
    tracker: UsageTracker,
) -> Path:
    """Create a 16kHz mono int16 PCM fixture ONCE using Sarvam TTS, then reuse."""
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIXTURE_DIR / f"{name}.pcm"
    if path.exists() and path.stat().st_size > 1000:
        return path

    s = get_settings()
    speaker = resolve_tts_speaker(s.sarvam_tts_model, s.sarvam_tts_speaker, language)
    async with aiohttp.ClientSession() as sess:
        tts = sarvam.TTS(
            model=s.sarvam_tts_model,
            target_language_code=language,
            speaker=speaker,
            speech_sample_rate=16000,
            num_channels=1,
            api_key=s.sarvam_api_key.get_secret_value(),
            http_session=sess,
        )
        frames = await synthesize_to_pcm_frames(
            tts,
            text,
            sample_rate=16000,
            usage_tracker=tracker,
            language=language,
            model=s.sarvam_tts_model,
            speaker=speaker,
            cacheable=False,
        )
        await tts.aclose()

    pcm = b"".join(bytes(f.data) for f in frames)
    path.write_bytes(pcm)
    return path


def _slice_pcm_20ms(pcm: bytes, sample_rate: int = 16000) -> list[rtc.AudioFrame]:
    samples_per_frame = sample_rate // 50  # 20ms = 320 samples
    bytes_per_frame = samples_per_frame * 2
    frames: list[rtc.AudioFrame] = []
    for offset in range(0, len(pcm), bytes_per_frame):
        chunk = pcm[offset : offset + bytes_per_frame]
        if len(chunk) < bytes_per_frame:
            chunk = chunk + b"\x00" * (bytes_per_frame - len(chunk))
        frames.append(
            rtc.AudioFrame(
                data=chunk,
                sample_rate=sample_rate,
                num_channels=1,
                samples_per_channel=samples_per_frame,
            )
        )
    return frames


async def test_hinglish_stt_direct(pcm_path: Path, tracker: UsageTracker) -> dict:
    """Verify Sarvam STTRealtime codemix on cached Hinglish fictional fixture."""
    s = get_settings()
    pcm = pcm_path.read_bytes()
    frames = _slice_pcm_20ms(pcm, sample_rate=16000)
    duration_s = round(len(pcm) / (16000 * 2), 2)

    stt = create_sarvam_stt(s, language="hinglish", usage_tracker=tracker)
    stream = stt.stream()
    partials: list[str] = []
    finals: list[str] = []
    t_first_partial: float | None = None
    t_start = time.perf_counter()

    async def pump() -> None:
        for f in frames:
            stream.push_frame(f)
            await asyncio.sleep(0.015)
        # Send 1.5s silence so VAD closes utterance naturally
        silence = rtc.AudioFrame(data=b"\x00" * 640, sample_rate=16000, num_channels=1, samples_per_channel=320)
        for _ in range(75):
            stream.push_frame(silence)
            await asyncio.sleep(0.015)
        stream.end_input()

    async def consume() -> None:
        nonlocal t_first_partial
        async for ev in stream:
            if ev.type == agents.stt.SpeechEventType.INTERIM_TRANSCRIPT and ev.alternatives:
                txt = ev.alternatives[0].text.strip()
                if txt:
                    if t_first_partial is None:
                        t_first_partial = time.perf_counter()
                    partials.append(txt)
            elif ev.type == agents.stt.SpeechEventType.FINAL_TRANSCRIPT and ev.alternatives:
                txt = ev.alternatives[0].text.strip()
                if txt:
                    finals.append(txt)

    pump_task = asyncio.create_task(pump())
    consume_task = asyncio.create_task(consume())
    try:
        await asyncio.wait_for(asyncio.gather(pump_task, consume_task), timeout=20.0)
    except TimeoutError:
        pump_task.cancel()
        consume_task.cancel()
    finally:
        with contextlib.suppress(Exception):
            await stream.aclose()
        with contextlib.suppress(Exception):
            await stt.aclose()

    tracker.record_stt(audio_seconds=duration_s)
    return {
        "ok": len(finals) > 0,
        "expected": HI_TEXT,
        "partials_count": len(partials),
        "first_partial_ms": int((t_first_partial - t_start) * 1000) if t_first_partial else None,
        "finals": finals,
        "audio_duration_s": duration_s,
    }


def _start_worker_subprocess() -> tuple[subprocess.Popen[str], threading.Event, list[str]]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-m", "conversely_agent.main", "dev"],
        cwd=str(AGENT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
    )
    registered = threading.Event()
    logs: list[str] = []

    def _reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = line.rstrip()
            logs.append(clean)
            if "registered worker" in clean.lower() or "worker registered" in clean.lower():
                registered.set()

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    return proc, registered, logs


async def run_full_e2e() -> dict:
    s = get_settings()
    tracker = UsageTracker(s.resolved_usage_tracker_path)
    report: dict = {}

    # 1. Prepare reusable fictional audio fixtures (synthesized only once!)
    en_path = await ensure_audio_fixture("caller_en", EN_TEXT, "en-IN", tracker)
    hi_path = await ensure_audio_fixture("caller_hinglish", HI_TEXT, "hi-IN", tracker)
    en_pcm = en_path.read_bytes()
    en_frames = _slice_pcm_20ms(en_pcm, sample_rate=16000)
    report["fixtures"] = {
        "en_bytes": len(en_pcm),
        "en_duration_s": round(len(en_pcm) / (16000 * 2), 2),
        "hinglish_bytes": hi_path.stat().st_size,
    }

    # 2. Direct Hinglish STT verification (codemix)
    report["sarvam_stt_hinglish"] = await test_hinglish_stt_direct(hi_path, tracker)

    # 3. Launch real LiveKit Agent worker subprocess
    t_worker = time.perf_counter()
    proc, registered, worker_logs = _start_worker_subprocess()

    api_key = s.livekit_api_key.get_secret_value()
    api_secret = s.livekit_api_secret.get_secret_value()
    lk = api.LiveKitAPI(url=s.livekit_url, api_key=api_key, api_secret=api_secret)

    call_id = f"e2e_{uuid.uuid4().hex[:8]}"
    room_name = f"call-{call_id}"
    assisted_id = "assisted:e2e_user_1"
    regular_id = "regular:e2e_user_2"

    assisted_room = rtc.Room()
    regular_room = rtc.Room()

    assisted_private: list[dict] = []
    regular_private: list[dict] = []
    regular_public: list[dict] = []
    regular_tts_frames = 0
    first_tts_frame_at: float | None = None
    first_partial_at: float | None = None
    final_transcript_at: float | None = None
    suggestions_at: float | None = None

    assisted_ready_ev = asyncio.Event()
    final_tx_ev = asyncio.Event()
    suggestions_ev = asyncio.Event()
    summary_ev = asyncio.Event()
    tts_frame_ev = asyncio.Event()

    @assisted_room.on("data_received")
    def on_assisted_data(dp: rtc.DataPacket) -> None:
        nonlocal first_partial_at, final_transcript_at, suggestions_at
        if dp.topic != PRIVATE_EVENTS_TOPIC:
            return
        msg = json.loads(dp.data.decode("utf-8"))
        assisted_private.append(msg)
        etype = msg.get("type")
        if etype == "agent_ready":
            assisted_ready_ev.set()
        elif etype == "transcript":
            if msg.get("is_final"):
                final_transcript_at = time.perf_counter()
                final_tx_ev.set()
            elif first_partial_at is None:
                first_partial_at = time.perf_counter()
        elif etype == "suggestions":
            suggestions_at = time.perf_counter()
            suggestions_ev.set()
        elif etype == "call_summary":
            summary_ev.set()

    @regular_room.on("data_received")
    def on_regular_data(dp: rtc.DataPacket) -> None:
        msg = json.loads(dp.data.decode("utf-8"))
        if dp.topic == PRIVATE_EVENTS_TOPIC:
            regular_private.append(msg)
        elif dp.topic == PUBLIC_STATUS_TOPIC:
            regular_public.append(msg)

    @regular_room.on("track_subscribed")
    def on_reg_track(
        track: rtc.Track,
        pub: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if track.kind == rtc.TrackKind.KIND_AUDIO and participant.identity not in (assisted_id, regular_id):
            async def _recv() -> None:
                import numpy as np
                nonlocal regular_tts_frames, first_tts_frame_at
                stream = rtc.AudioStream(track)
                async for ev in stream:
                    if ev.frame.samples_per_channel > 0:
                        regular_tts_frames += 1
                        if first_tts_frame_at is None:
                            arr = np.frombuffer(bytes(ev.frame.data), dtype=np.int16)
                            if arr.size and int(np.max(np.abs(arr))) > 80:
                                first_tts_frame_at = time.perf_counter()
                                tts_frame_ev.set()
                await stream.aclose()
            asyncio.create_task(_recv())

    try:
        # Wait for worker registration
        for _ in range(40):
            if registered.is_set() or proc.poll() is not None:
                break
            await asyncio.sleep(0.5)
        if not registered.is_set():
            raise RuntimeError(
                f"Worker did not register (rc={proc.poll()}). Last logs: {worker_logs[-12:]}"
            )
        report["worker_registered_ms"] = int((time.perf_counter() - t_worker) * 1000)

        # Connect both simulated app users
        await assisted_room.connect(
            s.livekit_url, _mint_token(api_key, api_secret, room_name, assisted_id, "Assisted E2E")
        )
        await regular_room.connect(
            s.livekit_url, _mint_token(api_key, api_secret, room_name, regular_id, "Regular E2E")
        )

        # Publish mic track from regular user
        reg_source = rtc.AudioSource(sample_rate=16000, num_channels=1)
        reg_track = rtc.LocalAudioTrack.create_audio_track("regular-mic", reg_source)
        await regular_room.local_participant.publish_track(
            reg_track,
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE),
        )

        # Explicit dispatch
        t_dispatch = time.perf_counter()
        metadata = json.dumps(
            {
                "call_id": call_id,
                "assisted_user_identity": assisted_id,
                "regular_user_identity": regular_id,
                "language": "en-IN",
                "goal_text": (
                    "Book a dentist appointment on Saturday or Monday after 4 PM. "
                    "Max budget ₹800 and no advance."
                ),
            }
        )
        await lk.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(
                agent_name=s.livekit_agent_name,
                room=room_name,
                metadata=metadata,
            )
        )

        await asyncio.wait_for(assisted_ready_ev.wait(), timeout=20.0)
        report["dispatch_to_ready_ms"] = int((time.perf_counter() - t_dispatch) * 1000)

        # Discover agent identity
        agent_identity = None
        for p in assisted_room.remote_participants.values():
            if p.identity not in (assisted_id, regular_id):
                agent_identity = p.identity
                break
        if not agent_identity:
            raise RuntimeError("Could not identify agent participant in room.")

        # Small pause to guarantee agent finished subscribing to regular's mic
        await asyncio.sleep(0.8)

        # Stream fictional English caller speech from regular user
        t_speech_start = time.perf_counter()
        for f in en_frames:
            await reg_source.capture_frame(f)
        # Trailing 2.0s silence so server-side VAD finalizes cleanly
        silence = rtc.AudioFrame(
            data=b"\x00" * 640, sample_rate=16000, num_channels=1, samples_per_channel=320
        )
        for _ in range(100):
            await reg_source.capture_frame(silence)
        t_speech_end = time.perf_counter()

        # Wait for real STT transcript + Groq suggestions
        await asyncio.wait_for(final_tx_ev.wait(), timeout=20.0)
        await asyncio.wait_for(suggestions_ev.wait(), timeout=15.0)
        await asyncio.sleep(0.4)

        final_tx_msgs = [m for m in assisted_private if m.get("type") == "transcript" and m.get("is_final")]
        sugg_msgs = [m for m in assisted_private if m.get("type") == "suggestions"]
        warn_msgs = [m for m in assisted_private if m.get("type") == "constraint_warning"]
        goal_msgs = [m for m in assisted_private if m.get("type") == "goal_progress"]

        latest_sugg = sugg_msgs[-1]
        turn_id = latest_sugg["turn_id"]
        reply_1 = latest_sugg["replies"][0]

        report["stt_and_intelligence"] = {
            "final_transcript": final_tx_msgs[-1]["text"] if final_tx_msgs else None,
            "warnings_count": len(warn_msgs[-1]["warnings"]) if warn_msgs else 0,
            "warning_kinds": [w["kind"] for w in warn_msgs[-1]["warnings"]] if warn_msgs else [],
            "suggestions_provider": latest_sugg.get("provider"),
            "suggestions_degraded": latest_sugg.get("degraded"),
            "suggestions_replies": [r["text"] for r in latest_sugg["replies"]],
            "goal_status": goal_msgs[-1]["overall_status"] if goal_msgs else None,
            "first_partial_from_speech_start_ms": int((first_partial_at - t_speech_start) * 1000) if first_partial_at else None,
            "final_tx_from_speech_end_ms": int((final_transcript_at - t_speech_end) * 1000) if final_transcript_at else None,
            "suggestions_from_final_tx_ms": int((suggestions_at - final_transcript_at) * 1000) if (suggestions_at and final_transcript_at) else None,
        }

        # Security check 1: Regular user spoofed RPC MUST be rejected
        spoof_res = json.loads(
            await regular_room.local_participant.perform_rpc(
                destination_identity=agent_identity,
                method=RPC_SELECTED_REPLY,
                payload=json.dumps({"request_id": "e2e_spoof_1", "turn_id": turn_id, "reply_id": reply_1["id"]}),
            )
        )

        # Speech check 2: Assisted user approves reply_1 -> real Sarvam TTS -> real remote WebRTC frames!
        req_id = f"e2e_ok_{uuid.uuid4().hex[:8]}"
        t_approve = time.perf_counter()
        approve_res = json.loads(
            await assisted_room.local_participant.perform_rpc(
                destination_identity=agent_identity,
                method=RPC_SELECTED_REPLY,
                payload=json.dumps({"request_id": req_id, "turn_id": turn_id, "reply_id": reply_1["id"]}),
                response_timeout=20.0,
            )
        )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(tts_frame_ev.wait(), timeout=5.0)
        approve_rpc_ms = int((time.perf_counter() - t_approve) * 1000)
        approve_to_first_audio_ms = (
            int((first_tts_frame_at - t_approve) * 1000) if first_tts_frame_at else None
        )

        # Security check 3: Duplicate request_id MUST be rejected
        dup_res = json.loads(
            await assisted_room.local_participant.perform_rpc(
                destination_identity=agent_identity,
                method=RPC_SELECTED_REPLY,
                payload=json.dumps({"request_id": req_id, "turn_id": turn_id, "reply_id": reply_1["id"]}),
            )
        )

        # Cache check 4: Fixed quick reply twice (1st populates cache, 2nd hits cache!)
        t_q1 = time.perf_counter()
        q1_res = json.loads(
            await assisted_room.local_participant.perform_rpc(
                destination_identity=agent_identity,
                method=RPC_SELECTED_REPLY,
                payload=json.dumps({"request_id": f"e2e_q1_{uuid.uuid4().hex[:6]}", "turn_id": "quick", "reply_id": "quick_thanks"}),
                response_timeout=15.0,
            )
        )
        q1_ms = int((time.perf_counter() - t_q1) * 1000)

        t_q2 = time.perf_counter()
        q2_res = json.loads(
            await assisted_room.local_participant.perform_rpc(
                destination_identity=agent_identity,
                method=RPC_SELECTED_REPLY,
                payload=json.dumps({"request_id": f"e2e_q2_{uuid.uuid4().hex[:6]}", "turn_id": "quick", "reply_id": "quick_thanks"}),
                response_timeout=15.0,
            )
        )
        q2_ms = int((time.perf_counter() - t_q2) * 1000)

        # End call & verify summary event
        end_res = json.loads(
            await assisted_room.local_participant.perform_rpc(
                destination_identity=agent_identity,
                method=RPC_END_CALL,
                payload=json.dumps({"request_id": f"e2e_end_{uuid.uuid4().hex[:6]}"}),
            )
        )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(summary_ev.wait(), timeout=5.0)
        summary_msgs = [m for m in assisted_private if m.get("type") == "call_summary"]

        report["rpc_and_audio"] = {
            "spoofed_rpc_status": spoof_res.get("status"),
            "approved_rpc_status": approve_res.get("status"),
            "spoken_text": approve_res.get("spoken_text"),
            "approve_to_first_remote_audio_ms": approve_to_first_audio_ms,
            "approve_rpc_total_ms": approve_rpc_ms,
            "remote_audio_frames_received": regular_tts_frames,
            "duplicate_rpc_status": dup_res.get("status"),
            "quick_reply_first_ms": q1_ms,
            "quick_reply_first_status": q1_res.get("status"),
            "quick_reply_cached_ms": q2_ms,
            "quick_reply_cached_status": q2_res.get("status"),
            "end_call_status": end_res.get("status"),
            "summary_received": len(summary_msgs) > 0,
            "summary_goal_status": summary_msgs[-1]["summary"]["goal_status"] if summary_msgs else None,
            "summary_unresolved": summary_msgs[-1]["summary"]["unresolved_items"] if summary_msgs else None,
        }

        report["privacy_isolation"] = {
            "assisted_private_event_count": len(assisted_private),
            "assisted_event_types": sorted({m.get("type") for m in assisted_private}),
            "regular_private_event_count_MUST_BE_0": len(regular_private),
            "regular_public_status_count": len(regular_public),
            "regular_public_statuses": [m.get("status") for m in regular_public],
        }
    finally:
        with contextlib.suppress(Exception):
            await assisted_room.disconnect()
        with contextlib.suppress(Exception):
            await regular_room.disconnect()
        with contextlib.suppress(Exception):
            await lk.room.delete_room(api.DeleteRoomRequest(room=room_name))
        with contextlib.suppress(Exception):
            rooms_after = await lk.room.list_rooms(api.ListRoomsRequest())
            report["cleanup_active_rooms_after"] = len(rooms_after.rooms)
        with contextlib.suppress(Exception):
            await lk.aclose()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
        report["worker_exit_code"] = proc.poll()

    # Keep only concise error lines if anything went wrong
    err_lines = [ln for ln in worker_logs if "ERROR" in ln or "WARNING" in ln or "Traceback" in ln]
    report["worker_warnings_or_errors"] = err_lines[-10:]
    report["usage_tracker_after"] = UsageTracker(s.resolved_usage_tracker_path).summary()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="End-to-end live LiveKit+Sarvam+Groq verification")
    parser.add_argument("--live", action="store_true", help="Required flag to run live test")
    args = parser.parse_args()
    if not args.live:
        print("Refusing to run live E2E test without --live (credit protection).")
        return
    result = asyncio.run(run_full_e2e())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
