"""Direct RTC LiveKit session controller for Conversely AI (Approach B).

Guarantees:
- AutoSubscribe.SUBSCRIBE_NONE — manually subscribes ONLY to regular_user audio.
- Never speaks automatically after receiving a transcript.
- Publishes approved TTS audio ONLY through explicit human-authorized RPCs.
- Suppresses acoustic echo / feedback using AcousticEchoGuard.
- Cancels stale LLM suggestion tasks when a newer final utterance arrives.
- Delivers private events ONLY via fail-closed EventEmitter.
- Guarantees resource cleanup & summary delivery on hangup / disconnect.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from typing import Any

from livekit import agents, rtc

from conversely_agent.communication.events import EventEmitter
from conversely_agent.communication.handlers import RPCHandler
from conversely_agent.communication.schemas import (
    RPC_CUSTOM_REPLY,
    RPC_END_CALL,
    RPC_SELECTED_REPLY,
    RPC_UPDATE_CALL_CONFIG,
    AgentActivityEvent,
    AgentErrorEvent,
    AgentReadyEvent,
    CallDispatchMetadata,
    CallSummary,
    CallSummaryEvent,
    SpeakingStatusEvent,
    TranscriptEvent,
)
from conversely_agent.config import Settings
from conversely_agent.intelligence.conversation import ConversationEngine
from conversely_agent.intelligence.phrases import get_quick_replies
from conversely_agent.services.backend_client import post_call_summary
from conversely_agent.services.llm import LLMService
from conversely_agent.services.speech_to_text import AcousticEchoGuard, create_sarvam_stt
from conversely_agent.services.text_to_speech import (
    FixedPhraseTTSCache,
    create_sarvam_tts,
    resolve_tts_speaker,
    synthesize_to_pcm_frames,
)
from conversely_agent.usage_tracker import UsageTracker

logger = logging.getLogger(__name__)


def parse_dispatch_metadata(raw_metadata: str | None) -> CallDispatchMetadata:
    """Parse and validate `ctx.job.metadata` JSON string."""
    if not raw_metadata or not raw_metadata.strip():
        raise ValueError("Missing job metadata. Explicit dispatch must include call configuration JSON.")
    try:
        parsed = json.loads(raw_metadata)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in job metadata: {exc.msg}") from exc
    return CallDispatchMetadata.model_validate(parsed)


class ConverselyCallSession:
    """Manages one isolated, human-in-the-loop Conversely AI LiveKit room."""

    def __init__(
        self,
        *,
        room: rtc.Room,
        metadata: CallDispatchMetadata,
        settings: Settings,
        usage_tracker: UsageTracker,
    ) -> None:
        self._room = room
        self._meta = metadata
        self._settings = settings
        self._usage = usage_tracker

        self._session_started_at = time.monotonic()
        self._shutdown_event = asyncio.Event()
        self._summary: CallSummary | None = None
        self._cleaned_up = False

        # Sub-services
        self._llm = LLMService(settings, usage_tracker=usage_tracker)
        self._stt = create_sarvam_stt(settings, language=metadata.language, usage_tracker=usage_tracker)
        self._tts_speaker = resolve_tts_speaker(
            settings.sarvam_tts_model, settings.sarvam_tts_speaker, metadata.language
        )
        self._tts = create_sarvam_tts(settings, language=metadata.language)
        self._tts_cache = FixedPhraseTTSCache(
            settings.resolved_tts_cache_dir,
            enabled=settings.tts_cache_enabled,
            sample_rate=settings.sarvam_tts_sample_rate,
        )
        self._echo_guard = AcousticEchoGuard(cooldown_ms=settings.echo_cooldown_ms)

        self._engine = ConversationEngine(
            call_id=metadata.call_id,
            goal_text=metadata.goal_text,
            language=metadata.language,
            constraints=metadata.constraints,
            purpose=metadata.purpose,
            tone=metadata.tone,
            opening_message=metadata.opening_message,
            additional_context=metadata.additional_context,
            llm=self._llm,
            use_llm=True,
        )

        self._emitter = EventEmitter(
            room.local_participant,
            assisted_user_identity=metadata.assisted_user_identity,
            regular_user_identity=metadata.regular_user_identity,
        )

        self._audio_source = rtc.AudioSource(
            sample_rate=settings.sarvam_tts_sample_rate,
            num_channels=1,
        )
        self._audio_track: rtc.LocalAudioTrack | None = None
        self._active_stt_task: asyncio.Task[None] | None = None
        self._active_analysis_task: asyncio.Task[None] | None = None
        self._current_stt_track_sid: str | None = None
        self._stt_audio_seconds: float = 0.0

        self._rpc_handler = RPCHandler(
            engine=self._engine,
            emitter=self._emitter,
            assisted_user_identity=metadata.assisted_user_identity,
            speak_callback=self._speak_approved_text,
            end_call_callback=self._finish_call,
        )

    async def run(self) -> None:
        """Start audio publishing, RPC registration, role-locked subscription, and wait."""
        try:
            await self._run_session()
        finally:
            await self._cleanup()

    async def _run_session(self) -> None:
        self._register_rpc_methods()
        self._register_room_events()

        # Publish agent's outbound voice track (silent until assisted user approves speech)
        self._audio_track = rtc.LocalAudioTrack.create_audio_track(
            "conversely-voice", self._audio_source
        )
        await self._room.local_participant.publish_track(
            self._audio_track,
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE),
        )

        # Subscribe to regular user's audio if they are already in the room
        for participant in self._room.remote_participants.values():
            self._maybe_subscribe_participant(participant)

        # Notify assisted user privately when present (avoids dropping agent_ready if
        # the agent joins before the assisted user finishes WebRTC connection).
        await self._emitter.send_public_status(SpeakingStatusEvent(status="idle"))
        if self._meta.assisted_user_identity in self._room.remote_participants:
            await self._send_ready_bundle()

        logger.info(
            "ConverselyCallSession ready (call_id=%s, regular=%s, assisted=%s)",
            self._meta.call_id,
            self._meta.regular_user_identity,
            self._meta.assisted_user_identity,
        )

        # Wait until call ends, participant disconnects, or max duration hits
        try:
            await asyncio.wait_for(
                self._shutdown_event.wait(),
                timeout=float(self._settings.max_call_duration_seconds),
            )
        except TimeoutError:
            logger.info("Max call duration reached for call_id=%s; closing cleanly.", self._meta.call_id)

    def _register_rpc_methods(self) -> None:
        lp = self._room.local_participant

        @lp.register_rpc_method(RPC_SELECTED_REPLY)
        async def on_selected_reply(data: rtc.RpcInvocationData) -> str:
            return await self._rpc_handler.handle_selected_reply(data.caller_identity, data.payload)

        @lp.register_rpc_method(RPC_CUSTOM_REPLY)
        async def on_custom_reply(data: rtc.RpcInvocationData) -> str:
            return await self._rpc_handler.handle_custom_reply(data.caller_identity, data.payload)

        @lp.register_rpc_method(RPC_UPDATE_CALL_CONFIG)
        async def on_update_config(data: rtc.RpcInvocationData) -> str:
            return await self._rpc_handler.handle_update_call_config(data.caller_identity, data.payload)

        @lp.register_rpc_method(RPC_END_CALL)
        async def on_end_call(data: rtc.RpcInvocationData) -> str:
            return await self._rpc_handler.handle_end_call(data.caller_identity, data.payload)

    def _register_room_events(self) -> None:
        @self._room.on("track_published")
        def on_track_published(
            publication: rtc.RemoteTrackPublication,
            participant: rtc.RemoteParticipant,
        ) -> None:
            if (
                participant.identity == self._meta.regular_user_identity
                and publication.kind == rtc.TrackKind.KIND_AUDIO
                and publication.source == rtc.TrackSource.SOURCE_MICROPHONE
            ):
                logger.info("Subscribing strictly to regular user audio track: %s", publication.sid)
                publication.set_subscribed(True)

        @self._room.on("track_subscribed")
        def on_track_subscribed(
            track: rtc.Track,
            publication: rtc.RemoteTrackPublication,
            participant: rtc.RemoteParticipant,
        ) -> None:
            if (
                participant.identity == self._meta.regular_user_identity
                and track.kind == rtc.TrackKind.KIND_AUDIO
                and publication.source == rtc.TrackSource.SOURCE_MICROPHONE
            ):
                self._start_stt_pipeline(track, publication.sid)

        @self._room.on("track_unsubscribed")
        def on_track_unsubscribed(
            track: rtc.Track,
            publication: rtc.RemoteTrackPublication,
            participant: rtc.RemoteParticipant,
        ) -> None:
            if (
                participant.identity == self._meta.regular_user_identity
                and publication.sid == self._current_stt_track_sid
            ):
                self._stop_stt_pipeline()

        @self._room.on("participant_disconnected")
        def on_participant_disconnected(participant: rtc.RemoteParticipant) -> None:
            if participant.identity in (
                self._meta.regular_user_identity,
                self._meta.assisted_user_identity,
            ):
                logger.info(
                    "Call participant '%s' disconnected (call_id=%s); finalizing session.",
                    participant.identity,
                    self._meta.call_id,
                )
                asyncio.create_task(self._finish_call())

        @self._room.on("participant_connected")
        def on_participant_connected(participant: rtc.RemoteParticipant) -> None:
            self._maybe_subscribe_participant(participant)
            if participant.identity == self._meta.assisted_user_identity:
                asyncio.create_task(self._send_ready_bundle())

        @self._room.on("reconnecting")
        def on_reconnecting() -> None:
            logger.warning("LiveKit room reconnecting (call_id=%s)", self._meta.call_id)
            asyncio.create_task(
                self._safe_send_activity("Connection unstable — reconnecting...")
            )

        @self._room.on("reconnected")
        def on_reconnected() -> None:
            logger.info("LiveKit room reconnected (call_id=%s)", self._meta.call_id)
            for participant in self._room.remote_participants.values():
                self._maybe_subscribe_participant(participant)
            asyncio.create_task(
                self._safe_send_activity("Reconnected — assistive call active")
            )

        @self._room.on("disconnected")
        def on_room_disconnected(_: Any = None) -> None:
            self._shutdown_event.set()

    async def _send_ready_bundle(self) -> None:
        """Send private agent_ready (with optional opening_draft) + current goal progress."""
        ready_quick_replies = get_quick_replies(self._meta.language)
        if self._meta.opening_message and self._meta.opening_message.strip():
            from conversely_agent.communication.schemas import SuggestedReply

            ready_quick_replies.insert(
                0,
                SuggestedReply(
                    id="opening_draft",
                    text=self._meta.opening_message.strip(),
                    intent="opening",
                ),
            )
        with contextlib.suppress(Exception):
            await self._emitter.send_private(
                AgentReadyEvent(
                    call_id=self._meta.call_id,
                    language=self._meta.language,
                    goal_text=self._meta.goal_text,
                    llm_primary=self._settings.llm_primary_provider,
                    quick_replies=ready_quick_replies,
                )
            )
            await self._emitter.send_private(self._engine.build_goal_event())

    async def _safe_send_activity(self, status: str) -> None:
        with contextlib.suppress(Exception):
            await self._emitter.send_private(
                AgentActivityEvent(call_id=self._meta.call_id, status=status)
            )

    def _maybe_subscribe_participant(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity != self._meta.regular_user_identity:
            return
        for publication in participant.track_publications.values():
            if publication.kind == rtc.TrackKind.KIND_AUDIO and publication.source == rtc.TrackSource.SOURCE_MICROPHONE:
                publication.set_subscribed(True)
                if publication.track is not None:
                    self._start_stt_pipeline(publication.track, publication.sid)

    def _stop_stt_pipeline(self) -> None:
        if self._active_stt_task and not self._active_stt_task.done():
            self._active_stt_task.cancel()
        self._active_stt_task = None
        self._current_stt_track_sid = None

    def _start_stt_pipeline(self, track: rtc.Track, track_sid: str) -> None:
        if self._current_stt_track_sid == track_sid and self._active_stt_task and not self._active_stt_task.done():
            return
        self._stop_stt_pipeline()
        self._current_stt_track_sid = track_sid
        self._active_stt_task = asyncio.create_task(
            self._run_stt_loop(track),
            name=f"stt-{self._meta.call_id}",
        )

    async def _run_stt_loop(self, track: rtc.Track) -> None:
        """Stream regular user audio (16kHz mono PCM) into Sarvam STTRealtime."""
        audio_stream = rtc.AudioStream(track, sample_rate=16000, num_channels=1)
        stt_stream = self._stt.stream()
        current_turn_id = self._engine.memory.next_turn_id()
        seen_finals: set[tuple[str, float, str]] = set()

        async def _pump_audio() -> None:
            async for event in audio_stream:
                frame = event.frame
                self._stt_audio_seconds += frame.samples_per_channel / max(1, frame.sample_rate)
                stt_stream.push_frame(frame)
            stt_stream.end_input()

        async def _consume_transcripts() -> None:
            nonlocal current_turn_id
            async for ev in stt_stream:
                if ev.type == agents.stt.SpeechEventType.INTERIM_TRANSCRIPT:
                    alt = ev.alternatives[0] if ev.alternatives else None
                    if not alt or not alt.text.strip():
                        continue
                    if self._echo_guard.is_probable_echo(alt.text):
                        logger.debug("Suppressed probable interim echo.")
                        continue
                    await self._emitter.send_private(
                        TranscriptEvent(
                            call_id=self._meta.call_id,
                            turn_id=current_turn_id,
                            text=alt.text.strip(),
                            is_final=False,
                            language=alt.language or self._meta.language,
                        )
                    )
                elif ev.type == agents.stt.SpeechEventType.FINAL_TRANSCRIPT:
                    alt = ev.alternatives[0] if ev.alternatives else None
                    if not alt or not alt.text.strip():
                        continue
                    text = alt.text.strip()
                    if self._echo_guard.is_probable_echo(text):
                        logger.info("Suppressed probable TTS echo transcript in call_id=%s.", self._meta.call_id)
                        continue
                    # Sarvam reuses a request ID across utterances in a stream.
                    # Suppress only a replay at the same known audio position.
                    end_time = getattr(alt, "end_time", 0)
                    if end_time:
                        key = (ev.request_id, end_time, text)
                        if key in seen_finals:
                            continue
                        seen_finals.add(key)
                    # Invalidate the old turn before exposing a new transcript.
                    if self._active_analysis_task and not self._active_analysis_task.done():
                        self._active_analysis_task.cancel()
                    self._engine.memory.latest_turn_id = current_turn_id
                    turn_id = current_turn_id
                    current_turn_id = self._engine.memory.next_turn_id()

                    await self._emitter.send_private(
                        TranscriptEvent(
                            call_id=self._meta.call_id,
                            turn_id=turn_id,
                            text=text,
                            is_final=True,
                            language=alt.language or self._meta.language,
                        )
                    )

                    self._active_analysis_task = asyncio.create_task(
                        self._analyze_and_emit(turn_id, text),
                        name=f"analyze-{turn_id}",
                    )
                    # Let the synchronous rule/memory stage run even when Sarvam
                    # has already buffered a second final event.
                    await asyncio.sleep(0)

        pump_task = asyncio.create_task(_pump_audio())
        consume_task = asyncio.create_task(_consume_transcripts())
        try:
            done, pending = await asyncio.wait(
                {pump_task, consume_task},
                return_when=asyncio.FIRST_EXCEPTION,
            )
            for task in pending:
                task.cancel()
            for task in done:
                exc = task.exception()
                if exc and not isinstance(exc, asyncio.CancelledError):
                    raise exc
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("STT pipeline error in call_id=%s", self._meta.call_id)
            self._usage.record_stt(audio_seconds=self._stt_audio_seconds, failed=True)
            self._stt_audio_seconds = 0.0
            await self._emitter.send_private(
                AgentErrorEvent(
                    call_id=self._meta.call_id,
                    code="stt_failed",
                    message=f"Speech recognition interrupted ({type(exc).__name__}). Reconnecting or retry.",
                    recoverable=True,
                )
            )
        finally:
            pump_task.cancel()
            consume_task.cancel()
            await asyncio.gather(pump_task, consume_task, return_exceptions=True)
            with contextlib.suppress(Exception):
                await stt_stream.aclose()
            with contextlib.suppress(Exception):
                await audio_stream.aclose()

    async def _analyze_and_emit(self, turn_id: str, text: str) -> None:
        try:
            result = await self._engine.process_caller_utterance(text, turn_id=turn_id)
            for activity in result.activities:
                await self._emitter.send_private(activity)
            if result.warning_event:
                await self._emitter.send_private(result.warning_event)
            await self._emitter.send_private(result.suggestions_event)
            await self._emitter.send_private(result.goal_event)
        except asyncio.CancelledError:
            logger.debug("Cancelled stale analysis task for %s", turn_id)
        except Exception as exc:
            logger.exception("Turn analysis failed for %s", turn_id)
            await self._emitter.send_private(
                AgentErrorEvent(
                    call_id=self._meta.call_id,
                    code="analysis_failed",
                    message=f"Could not generate suggestions ({type(exc).__name__}). Quick replies still work.",
                    recoverable=True,
                    turn_id=turn_id,
                )
            )

    async def _speak_approved_text(self, text: str, cacheable: bool) -> None:
        """Synthesize and publish ONLY explicitly approved user text."""
        await self._emitter.send_public_status(SpeakingStatusEvent(status="synthesizing"))
        self._echo_guard.mark_speaking_started(text)
        try:
            frames = await synthesize_to_pcm_frames(
                self._tts,
                text,
                sample_rate=self._settings.sarvam_tts_sample_rate,
                usage_tracker=self._usage,
                cache=self._tts_cache,
                language=self._meta.language,
                model=self._settings.sarvam_tts_model,
                speaker=self._tts_speaker,
                cacheable=cacheable,
            )
            await self._emitter.send_public_status(SpeakingStatusEvent(status="speaking"))
            for frame in frames:
                await self._audio_source.capture_frame(frame)
            await self._audio_source.wait_for_playout()
            await self._emitter.send_public_status(SpeakingStatusEvent(status="idle"))
        except Exception:
            await self._emitter.send_public_status(SpeakingStatusEvent(status="error"))
            raise
        finally:
            self._echo_guard.mark_speaking_finished()

    async def _send_summary_once(self) -> None:
        if self._summary is not None:
            return
        self._summary = self._engine.generate_summary()
        try:
            await self._emitter.send_private(
                CallSummaryEvent(call_id=self._meta.call_id, summary=self._summary)
            )
        except Exception as exc:
            logger.warning("Could not deliver live summary event (participant may have left): %s", type(exc).__name__)

    async def _finish_call(self) -> None:
        await self._send_summary_once()
        self._shutdown_event.set()

    async def _cleanup(self) -> None:
        if self._cleaned_up:
            return
        self._cleaned_up = True

        await self._send_summary_once()
        pending = [t for t in (self._active_stt_task, self._active_analysis_task) if t]
        self._stop_stt_pipeline()
        if self._active_analysis_task and not self._active_analysis_task.done():
            self._active_analysis_task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        with contextlib.suppress(Exception):
            await self._audio_source.aclose()

        if self._stt_audio_seconds > 0:
            self._usage.record_stt(audio_seconds=self._stt_audio_seconds)
            self._stt_audio_seconds = 0.0

        elapsed = time.monotonic() - self._session_started_at
        self._usage.record_livekit_session(session_seconds=elapsed)

        with contextlib.suppress(Exception):
            await self._stt.aclose()
        with contextlib.suppress(Exception):
            await self._tts.aclose()
        with contextlib.suppress(Exception):
            await self._llm.aclose()

        # Keep callback latency off the hang-up RPC path.
        if self._summary is not None:
            await post_call_summary(self._settings, self._summary)
        logger.info(
            "Session cleaned up cleanly (call_id=%s, duration=%.1fs, private_events=%d)",
            self._meta.call_id,
            elapsed,
            self._emitter.sent_private_count,
        )
