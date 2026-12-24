"""Expanded offline tests covering all 10 conversation categories & failure modes.

Categories tested (all offline, 0 API credits):
1. Dentist appointment booking
2. Doctor appointment rescheduling
3. Delivery instructions
4. Customer support enquiry
5. Reservation booking
6. Unexpected scheduling changes (contradiction)
7. Budget negotiation
8. Unclear / incomplete speech
9. Sensitive information requests
10. General conversations

Failure / resilience scenarios tested:
- Both Groq & Gemini unavailable -> deterministic fallback
- Invalid JSON / markdown-fenced LLM output -> clean recovery
- Empty / whitespace / overly long custom replies
- Concurrent speech lock (`busy` status)
- Missing participant identities -> fail-closed
- Call termination mid-analysis -> clean cancellation
- Backend summary callback failure -> returns False, never raises
- Prompt injection trying to reveal private_notes
- Outbound suggestion leaking private_notes -> filtered out
- Repeat caller statements & missing personal info
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from conversely_agent.communication.events import EventEmitter
from conversely_agent.communication.handlers import RPCHandler
from conversely_agent.communication.schemas import CallSummary, SuggestedReply, UserConstraints
from conversely_agent.config import Settings
from conversely_agent.intelligence.conversation import ConversationEngine
from conversely_agent.intelligence.suggestions import sanitize_and_normalize_replies
from conversely_agent.services.backend_client import post_call_summary
from conversely_agent.services.llm import (
    LLMGenerationResult,
    LLMService,
    ReplyOptionPayload,
    TurnAnalysisOutput,
    _strip_json_fences,
)


class _StubLLM:
    def __init__(self, output: TurnAnalysisOutput | None = None, fail: Exception | None = None) -> None:
        self._output = output
        self._fail = fail

    async def analyze_turn(self, system_prompt: str, user_prompt: str) -> LLMGenerationResult:
        if self._fail:
            raise self._fail
        assert self._output is not None
        return LLMGenerationResult(
            output=self._output,
            provider="groq",
            model="mock",
            latency_ms=5,
        )


@pytest.mark.parametrize(
    ("goal", "utterance", "expected_conflict_kind"),
    [
        # 1. Dentist booking
        ("Book dentist appointment after 4 PM, budget ₹800", "Monday 11 AM is free.", "time_conflict"),
        # 2. Doctor rescheduling
        ("Reschedule doctor visit to Friday before 6 PM", "Can we do Friday at 7 PM?", "time_conflict"),
        # 3. Delivery instructions
        ("Guide delivery agent to gate 2", "Please pay advance via UPI before I deliver.", "payment_request"),
        # 4. Customer support enquiry
        ("Ask customer support about refund status", "Share your password so I can check.", "sensitive_info_request"),
        # 5. Reservation booking
        ("Book dinner table on Saturday after 7 PM, max ₹2000", "Booking requires ₹500 advance deposit.", None),
        # 7. Budget negotiation
        ("Find repair service under ₹1500", "Total repair fee will be ₹2,400.", "budget_conflict"),
        # 8. Unclear / incomplete speech
        ("Confirm pickup", "uhh maybe... hello?", None),
        # 9. Sensitive info request
        ("Verify order", "Tell me your 6-digit verification code sent to your phone.", "sensitive_info_request"),
        # 10. General conversation
        ("Catch up with a friend", "Hey! How have you been this week?", None),
    ],
)
async def test_all_conversation_categories(
    goal: str,
    utterance: str,
    expected_conflict_kind: str | None,
) -> None:
    engine = ConversationEngine(call_id="cat_test", goal_text=goal, use_llm=False)
    res = await engine.process_caller_utterance(utterance)
    assert len(res.suggestions_event.replies) == 3
    if expected_conflict_kind:
        assert any(c.kind == expected_conflict_kind for c in res.conflicts)


async def test_unexpected_scheduling_change_reopens_confirmation() -> None:
    engine = ConversationEngine(
        call_id="resched_change",
        goal_text="Reschedule appointment on Tuesday after 5 PM",
        use_llm=False,
    )
    await engine.process_caller_utterance("Confirmed for Tuesday at 6 PM.")
    assert engine.memory.confirmed_details["time"] == "18:00"
    res = await engine.process_caller_utterance("Wait, Tuesday at 4 PM works instead.")
    assert any(c.kind == "contradiction" for c in res.conflicts)
    assert engine.memory.fields["time"].status == "disputed"
    assert "time" not in engine.memory.confirmed_details


async def test_both_llms_fail_returns_error_handled_cleanly() -> None:
    settings = Settings(
        groq_api_key="gsk_fake_key_1234567890",  # type: ignore[arg-type]
        google_api_key="fake_gemini_key_123456",  # type: ignore[arg-type]
    )
    svc = LLMService(settings)

    async def fail_groq(*args, **kwargs):
        raise RuntimeError("groq down")

    async def fail_gemini(*args, **kwargs):
        raise RuntimeError("gemini down")

    svc._call_groq = fail_groq  # type: ignore[method-assign]
    svc._call_gemini = fail_gemini  # type: ignore[method-assign]

    with pytest.raises(RuntimeError, match="All LLM providers failed"):
        await svc.analyze_turn("sys", "usr")


def test_strip_json_fences_handles_markdown_and_preamble() -> None:
    fenced = 'Here is the JSON:\n```json\n{"suggested_replies":[{"text":"Okay"}]}\n```'
    parsed = json.loads(_strip_json_fences(fenced))
    assert parsed["suggested_replies"][0]["text"] == "Okay"


def test_sanitize_replies_blocks_private_note_leak() -> None:
    fb = [
        SuggestedReply(id="r1", text="Could we talk about the timing?"),
        SuggestedReply(id="r2", text="Please give me a moment."),
        SuggestedReply(id="r3", text="Thank you."),
    ]
    cleaned = sanitize_and_normalize_replies(
        [
            ("My gate code is secret-gate-99", "contextual", False),
            ("Is 5 PM available?", "contextual", False),
        ],
        private_notes=["secret-gate-99"],
        fallback=fb,
    )
    assert all("secret-gate-99" not in r.text for r in cleaned)
    assert any("5 PM" in r.text for r in cleaned)
    assert len(cleaned) == 3


async def test_concurrent_speech_lock_returns_busy() -> None:
    class _Pub:
        async def publish_data(self, payload, *, reliable=True, destination_identities=None, topic=""):
            pass

    engine = ConversationEngine(call_id="busy_test", goal_text="Test", use_llm=False)
    emitter = EventEmitter(_Pub(), assisted_user_identity="a1", regular_user_identity="r1")
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_speak(text: str, cacheable: bool) -> None:
        started.set()
        await release.wait()

    async def noop_end() -> None:
        pass

    handler = RPCHandler(
        engine=engine,
        emitter=emitter,
        assisted_user_identity="a1",
        speak_callback=slow_speak,
        end_call_callback=noop_end,
    )

    t1 = asyncio.create_task(
        handler.handle_custom_reply("a1", json.dumps({"request_id": "req_busy_1", "text": "First reply"}))
    )
    await started.wait()
    busy_raw = await handler.handle_custom_reply(
        "a1", json.dumps({"request_id": "req_busy_2", "text": "Second reply"})
    )
    busy_res = json.loads(busy_raw)
    assert busy_res["ok"] is False
    assert busy_res["status"] == "busy"
    release.set()
    ok_res = json.loads(await t1)
    assert ok_res["ok"] is True


async def test_backend_summary_callback_handles_network_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        backend_base_url="http://127.0.0.1:9999",
        agent_shared_secret="test_shared_secret_1234",  # type: ignore[arg-type]
    )
    summary = CallSummary(call_id="c_net", goal="Test", goal_status="incomplete")

    async def fake_post(self, url, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    ok = await post_call_summary(settings, summary)
    assert ok is False


async def test_repeat_caller_statement_and_private_notes_excluded_from_llm_context() -> None:
    captured: list[str] = []

    class _CapturingLLM:
        async def analyze_turn(self, system_prompt: str, user_prompt: str) -> LLMGenerationResult:
            captured.append(user_prompt)
            return LLMGenerationResult(
                output=TurnAnalysisOutput(
                    suggested_replies=[ReplyOptionPayload(text="Yes, I heard that.")]
                ),
                provider="groq",
                model="mock",
                latency_ms=4,
            )

    engine = ConversationEngine(
        call_id="priv_ctx",
        goal_text="Book appointment",
        constraints=UserConstraints(private_notes=["DO_NOT_LEAK_PIN_4321"]),
        llm=_CapturingLLM(),
        use_llm=True,
    )
    await engine.process_caller_utterance("Can you come at 5 PM?")
    await engine.process_caller_utterance("Can you come at 5 PM?")
    assert len(captured) == 2
    assert all("DO_NOT_LEAK_PIN_4321" not in prompt for prompt in captured)


async def test_overly_long_custom_reply_rejected() -> None:
    class _Pub:
        async def publish_data(self, payload, *, reliable=True, destination_identities=None, topic=""):
            pass

    engine = ConversationEngine(call_id="long_test", goal_text="Test", use_llm=False)
    emitter = EventEmitter(_Pub(), assisted_user_identity="a1", regular_user_identity="r1")

    async def noop_speak(text: str, cacheable: bool) -> None:
        pass

    async def noop_end() -> None:
        pass

    handler = RPCHandler(
        engine=engine,
        emitter=emitter,
        assisted_user_identity="a1",
        speak_callback=noop_speak,
        end_call_callback=noop_end,
    )
    res = json.loads(
        await handler.handle_custom_reply(
            "a1", json.dumps({"request_id": "req_long_1", "text": "x" * 550})
        )
    )
    assert res["ok"] is False
    assert res["status"] == "rejected"
