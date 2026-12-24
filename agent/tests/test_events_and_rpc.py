"""Offline tests for fail-closed private events and authorized RPC handlers."""

from __future__ import annotations

import json

import pytest

from conversely_agent.communication.events import EventEmitter, PrivateEventError
from conversely_agent.communication.handlers import RPCHandler
from conversely_agent.communication.schemas import (
    PRIVATE_EVENTS_TOPIC,
    PUBLIC_STATUS_TOPIC,
    SpeakingStatusEvent,
    SuggestedReply,
    TranscriptEvent,
)
from conversely_agent.intelligence.conversation import ConversationEngine


class _RecordingPublisher:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def publish_data(
        self,
        payload: bytes | str,
        *,
        reliable: bool = True,
        destination_identities: list[str] | None = None,
        topic: str = "",
    ) -> None:
        self.messages.append(
            {
                "payload": json.loads(payload.decode("utf-8") if isinstance(payload, bytes) else payload),
                "reliable": reliable,
                "destination_identities": destination_identities,
                "topic": topic,
            }
        )


async def test_private_events_never_broadcast() -> None:
    pub = _RecordingPublisher()
    emitter = EventEmitter(
        pub,
        assisted_user_identity="assisted:u1",
        regular_user_identity="regular:u2",
    )
    await emitter.send_private(
        TranscriptEvent(call_id="c1", turn_id="turn_01", text="Hello", is_final=True)
    )
    assert len(pub.messages) == 1
    assert pub.messages[0]["topic"] == PRIVATE_EVENTS_TOPIC
    assert pub.messages[0]["destination_identities"] == ["assisted:u1"]
    assert pub.messages[0]["reliable"] is True


async def test_public_status_contains_no_private_data() -> None:
    pub = _RecordingPublisher()
    emitter = EventEmitter(
        pub,
        assisted_user_identity="assisted:u1",
        regular_user_identity="regular:u2",
    )
    await emitter.send_public_status(SpeakingStatusEvent(status="speaking"))
    assert pub.messages[0]["topic"] == PUBLIC_STATUS_TOPIC
    assert set(pub.messages[0]["payload"].keys()) == {"schema_version", "type", "status", "timestamp"}


def test_emitter_fails_closed_on_missing_or_identical_ids() -> None:
    pub = _RecordingPublisher()
    with pytest.raises(ValueError):
        EventEmitter(pub, assisted_user_identity="", regular_user_identity="regular:u2")
    with pytest.raises(ValueError):
        EventEmitter(pub, assisted_user_identity="u1", regular_user_identity="u1")


async def test_emitter_rejects_public_event_on_private_channel() -> None:
    pub = _RecordingPublisher()
    emitter = EventEmitter(pub, assisted_user_identity="a1", regular_user_identity="r1")
    with pytest.raises(PrivateEventError):
        await emitter.send_private(SpeakingStatusEvent(status="idle"))  # type: ignore[arg-type]


async def test_rpc_auth_dedup_staleness_and_tts_failure() -> None:
    pub = _RecordingPublisher()
    emitter = EventEmitter(pub, assisted_user_identity="assisted:u1", regular_user_identity="regular:u2")
    engine = ConversationEngine(call_id="c1", goal_text="Book dentist", use_llm=False)

    # Seed turn suggestions
    engine.memory.store_suggestions(
        "turn_01",
        [SuggestedReply(id="reply_1", text="Could we try 5 PM?")],
    )
    engine.memory.latest_turn_id = "turn_01"

    spoken: list[str] = []
    ended = False
    fail_next_tts = False

    async def fake_speak(text: str, cacheable: bool) -> None:
        if fail_next_tts:
            raise RuntimeError("sarvam down")
        spoken.append(text)

    async def fake_end() -> None:
        nonlocal ended
        ended = True

    handler = RPCHandler(
        engine=engine,
        emitter=emitter,
        assisted_user_identity="assisted:u1",
        speak_callback=fake_speak,
        end_call_callback=fake_end,
    )

    # 1. Unauthorized caller rejected
    r_unauth = json.loads(
        await handler.handle_selected_reply(
            "regular:u2",
            json.dumps({"request_id": "req_0001", "turn_id": "turn_01", "reply_id": "reply_1"}),
        )
    )
    assert r_unauth["ok"] is False
    assert r_unauth["status"] == "unauthorized"
    assert spoken == []

    # 2. Authorized reply accepted & resolves exact stored text
    r_ok = json.loads(
        await handler.handle_selected_reply(
            "assisted:u1",
            json.dumps({"request_id": "req_0002", "turn_id": "turn_01", "reply_id": "reply_1"}),
        )
    )
    assert r_ok["ok"] is True
    assert r_ok["status"] == "accepted"
    assert r_ok["spoken_text"] == "Could we try 5 PM?"
    assert spoken == ["Could we try 5 PM?"]

    # 3. Duplicate request_id ignored (no repeat speech!)
    r_dup = json.loads(
        await handler.handle_selected_reply(
            "assisted:u1",
            json.dumps({"request_id": "req_0002", "turn_id": "turn_01", "reply_id": "reply_1"}),
        )
    )
    assert r_dup["status"] == "duplicate"
    assert len(spoken) == 1

    # 4. Stale turn rejected for contextual suggestion, allowed for quick reply
    engine.memory.latest_turn_id = "turn_08"
    r_stale = json.loads(
        await handler.handle_selected_reply(
            "assisted:u1",
            json.dumps({"request_id": "req_0003", "turn_id": "turn_01", "reply_id": "reply_1"}),
        )
    )
    assert r_stale["status"] == "stale"

    r_quick = json.loads(
        await handler.handle_selected_reply(
            "assisted:u1",
            json.dumps({"request_id": "req_0004", "turn_id": "quick", "reply_id": "quick_repeat"}),
        )
    )
    assert r_quick["ok"] is True
    assert r_quick["spoken_text"] == "Please repeat that."

    # 5. TTS failure emits recoverable agent_error
    fail_next_tts = True
    r_err = json.loads(
        await handler.handle_custom_reply(
            "assisted:u1",
            json.dumps({"request_id": "req_0005", "text": "Hello doctor"}),
        )
    )
    assert r_err["status"] == "error"
    assert any(m["payload"].get("code") == "tts_failed" for m in pub.messages)

    # 6. Update config (goal + language) and end call
    r_cfg = json.loads(
        await handler.handle_update_call_config(
            "assisted:u1",
            json.dumps({
                "request_id": "req_0006",
                "language": "hi-IN",
                "goal_text": "Book dentist on Friday after 5 PM, max ₹900, no advance",
            }),
        )
    )
    assert r_cfg["ok"] is True
    assert engine.memory.language == "hi-IN"
    assert engine.memory.constraints.preferred_day == "Friday"
    assert engine.memory.constraints.max_budget == 900.0
    assert any(m["payload"].get("type") == "goal_progress" for m in pub.messages)

    r_end = json.loads(
        await handler.handle_end_call("assisted:u1", json.dumps({"request_id": "req_0007"}))
    )
    assert r_end["ok"] is True
    assert ended is True
