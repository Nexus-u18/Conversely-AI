"""Authorized LiveKit RPC handlers for Conversely AI.

Enforces:
- Strict caller identity authorization (only assisted_user_identity may invoke).
- Unique request_id deduplication (never speaks the same request twice).
- Exact server-side reply resolution for selected_reply (prevents tampering).
- Single-flight speech lock (prevents overlapping synthesized audio).
- Stale-turn detection (optional warning/rejection when turn no longer exists).
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import ValidationError

from conversely_agent.communication.events import EventEmitter
from conversely_agent.communication.schemas import (
    AgentErrorEvent,
    ConstraintWarningEvent,
    CustomReplyRequest,
    EndCallRequest,
    RpcResponse,
    SelectedReplyRequest,
    UpdateCallConfigRequest,
)
from conversely_agent.intelligence.conversation import ConversationEngine
from conversely_agent.intelligence.phrases import quick_reply_lookup
from conversely_agent.intelligence.safety import validate_custom_reply_text

logger = logging.getLogger(__name__)

SpeakCallback = Callable[[str, bool], Awaitable[None]]  # (text, is_cacheable_fixed_phrase)
EndCallCallback = Callable[[], Awaitable[None]]


class RPCHandler:
    """Validates and executes user-authorized RPC calls from the assisted user."""

    def __init__(
        self,
        *,
        engine: ConversationEngine,
        emitter: EventEmitter,
        assisted_user_identity: str,
        speak_callback: SpeakCallback,
        end_call_callback: EndCallCallback,
        stale_turn_max_lag: int = 0,
    ) -> None:
        self._engine = engine
        self._emitter = emitter
        self._assisted_id = assisted_user_identity
        self._speak = speak_callback
        self._end_call = end_call_callback
        self._speech_lock = asyncio.Lock()
        self._stale_turn_max_lag = stale_turn_max_lag

    def _authorize(self, caller_identity: str, method: str) -> RpcResponse | None:
        if caller_identity != self._assisted_id:
            logger.warning(
                "Unauthorized RPC '%s' attempt from '%s' (expected '%s')",
                method,
                caller_identity,
                self._assisted_id,
            )
            return RpcResponse(
                ok=False,
                status="unauthorized",
                reason="Only the assisted user is authorized to perform this action.",
            )
        return None

    @staticmethod
    def _parse_json(raw_payload: str) -> dict[str, Any] | None:
        try:
            data = json.loads(raw_payload or "{}")
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _turn_number(turn_id: str) -> int | None:
        if turn_id.startswith("turn_"):
            suffix = turn_id[5:]
            if suffix.isdigit():
                return int(suffix)
        return None

    def _is_stale_turn(self, turn_id: str) -> bool:
        if turn_id in ("quick", "global", "turn_00"):
            return False
        latest = self._engine.memory.latest_turn_id
        if not latest or latest == turn_id:
            return False
        req_num = self._turn_number(turn_id)
        lat_num = self._turn_number(latest)
        if req_num is not None and lat_num is not None:
            return (lat_num - req_num) > self._stale_turn_max_lag
        return False

    async def handle_selected_reply(self, caller_identity: str, raw_payload: str) -> str:
        auth_err = self._authorize(caller_identity, "selected_reply")
        if auth_err:
            return auth_err.model_dump_json()

        data = self._parse_json(raw_payload)
        if data is None:
            return RpcResponse(ok=False, status="rejected", reason="Invalid JSON payload.").model_dump_json()

        try:
            req = SelectedReplyRequest.model_validate(data)
        except ValidationError as exc:
            return RpcResponse(ok=False, status="rejected", reason=f"Schema error: {exc.errors()[0]['msg']}").model_dump_json()

        if not self._engine.memory.register_request_id(req.request_id):
            return RpcResponse(
                ok=False,
                status="duplicate",
                request_id=req.request_id,
                reason="Duplicate request_id ignored to prevent repeat speech.",
            ).model_dump_json()

        # Check staleness for contextual suggestions (fixed quick replies & opening_draft stay valid anytime)
        is_quick = (
            req.reply_id == "opening_draft"
            or req.reply_id in quick_reply_lookup(self._engine.memory.language)
        )
        if not is_quick and self._is_stale_turn(req.turn_id):
            return RpcResponse(
                ok=False,
                status="stale",
                request_id=req.request_id,
                reason="This suggestion is from an outdated conversation turn.",
            ).model_dump_json()

        resolved = self._engine.resolve_approved_reply(req.turn_id, req.reply_id)
        if resolved is None:
            return RpcResponse(
                ok=False,
                status="rejected",
                request_id=req.request_id,
                reason=f"Reply '{req.reply_id}' not found for turn '{req.turn_id}'.",
            ).model_dump_json()

        if self._speech_lock.locked():
            return RpcResponse(
                ok=False,
                status="busy",
                request_id=req.request_id,
                reason="Agent is currently speaking another approved reply.",
            ).model_dump_json()

        async with self._speech_lock:
            try:
                await self._speak(resolved.text, req.reply_id.startswith("quick_"))
                self._engine.record_spoken_reply(resolved.text, turn_id=req.turn_id)
                return RpcResponse(
                    ok=True,
                    status="accepted",
                    request_id=req.request_id,
                    spoken_text=resolved.text,
                ).model_dump_json()
            except Exception as exc:
                logger.exception("TTS playback failed for request_id=%s", req.request_id)
                await self._emitter.send_private(
                    AgentErrorEvent(
                        call_id=self._engine.memory.call_id,
                        code="tts_failed",
                        message="Could not synthesize the selected reply. Please retry.",
                        recoverable=True,
                        turn_id=req.turn_id,
                    )
                )
                return RpcResponse(
                    ok=False,
                    status="error",
                    request_id=req.request_id,
                    reason=f"Speech synthesis failed: {type(exc).__name__}",
                ).model_dump_json()

    async def handle_custom_reply(self, caller_identity: str, raw_payload: str) -> str:
        auth_err = self._authorize(caller_identity, "custom_reply")
        if auth_err:
            return auth_err.model_dump_json()

        data = self._parse_json(raw_payload)
        if data is None:
            return RpcResponse(ok=False, status="rejected", reason="Invalid JSON payload.").model_dump_json()

        try:
            req = CustomReplyRequest.model_validate(data)
        except ValidationError as exc:
            return RpcResponse(ok=False, status="rejected", reason=f"Schema error: {exc.errors()[0]['msg']}").model_dump_json()

        if not self._engine.memory.register_request_id(req.request_id):
            return RpcResponse(
                ok=False,
                status="duplicate",
                request_id=req.request_id,
                reason="Duplicate request_id ignored to prevent repeat speech.",
            ).model_dump_json()

        valid, err_msg, clean_text = validate_custom_reply_text(req.text)
        if not valid:
            return RpcResponse(
                ok=False,
                status="rejected",
                request_id=req.request_id,
                reason=err_msg,
            ).model_dump_json()

        if self._speech_lock.locked():
            return RpcResponse(
                ok=False,
                status="busy",
                request_id=req.request_id,
                reason="Agent is currently speaking another approved reply.",
            ).model_dump_json()

        async with self._speech_lock:
            try:
                turn_id = self._engine.memory.latest_turn_id
                await self._speak(clean_text, False)
                self._engine.record_spoken_reply(clean_text, turn_id=turn_id or "turn_00")
                return RpcResponse(
                    ok=True,
                    status="accepted",
                    request_id=req.request_id,
                    spoken_text=clean_text,
                ).model_dump_json()
            except Exception as exc:
                logger.exception("TTS playback failed for custom request_id=%s", req.request_id)
                await self._emitter.send_private(
                    AgentErrorEvent(
                        call_id=self._engine.memory.call_id,
                        code="tts_failed",
                        message="Could not synthesize your custom reply. Your text is preserved; please retry.",
                        recoverable=True,
                    )
                )
                return RpcResponse(
                    ok=False,
                    status="error",
                    request_id=req.request_id,
                    reason=f"Speech synthesis failed: {type(exc).__name__}",
                ).model_dump_json()

    async def handle_update_call_config(self, caller_identity: str, raw_payload: str) -> str:
        auth_err = self._authorize(caller_identity, "update_call_config")
        if auth_err:
            return auth_err.model_dump_json()

        data = self._parse_json(raw_payload)
        if data is None:
            return RpcResponse(ok=False, status="rejected", reason="Invalid JSON payload.").model_dump_json()

        try:
            req = UpdateCallConfigRequest.model_validate(data)
        except ValidationError as exc:
            return RpcResponse(ok=False, status="rejected", reason=f"Schema error: {exc.errors()[0]['msg']}").model_dump_json()

        if not self._engine.memory.register_request_id(req.request_id):
            return RpcResponse(ok=False, status="duplicate", request_id=req.request_id).model_dump_json()

        goal_event = self._engine.update_config(
            goal_text=req.goal_text,
            constraints=req.constraints,
            language=req.language,
            purpose=req.purpose,
            tone=req.tone,
            opening_message=req.opening_message,
            additional_context=req.additional_context,
        )
        await self._emitter.send_private(ConstraintWarningEvent(
            call_id=self._engine.memory.call_id,
            turn_id=self._engine.memory.latest_turn_id or "quick",
            warnings=self._engine.memory.active_conflicts,
        ))
        await self._emitter.send_private(goal_event)
        return RpcResponse(ok=True, status="accepted", request_id=req.request_id).model_dump_json()

    async def handle_end_call(self, caller_identity: str, raw_payload: str) -> str:
        auth_err = self._authorize(caller_identity, "end_call")
        if auth_err:
            return auth_err.model_dump_json()

        data = self._parse_json(raw_payload)
        if data is None:
            return RpcResponse(ok=False, status="rejected", reason="Invalid JSON payload.").model_dump_json()

        try:
            req = EndCallRequest.model_validate(data)
        except ValidationError as exc:
            return RpcResponse(ok=False, status="rejected", reason=f"Schema error: {exc.errors()[0]['msg']}").model_dump_json()

        if not self._engine.memory.register_request_id(req.request_id):
            return RpcResponse(ok=False, status="duplicate", request_id=req.request_id).model_dump_json()

        await self._end_call()
        return RpcResponse(ok=True, status="accepted", request_id=req.request_id).model_dump_json()
