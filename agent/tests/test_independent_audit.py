"""Adversarial and cross-domain tests. All provider responses here are synthetic."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from conversely_agent.communication.schemas import UserConstraints
from conversely_agent.intelligence.conversation import ConversationEngine
from conversely_agent.intelligence.suggestions import build_turn_user_prompt
from conversely_agent.services.llm import LLMGenerationResult, TurnAnalysisOutput


def engine(**kwargs):
    return ConversationEngine(
        call_id="audit",
        goal_text="Book an appointment",
        constraints=UserConstraints(
            preferred_day="Saturday",
            alternative_days=["Monday"],
            available_after="16:00",
            available_before="20:00",
            advance_payment_allowed=False,
            max_budget=800,
        ),
        **kwargs,
    )


def kinds(result):
    return {w.kind for w in result.conflicts}


@pytest.mark.parametrize(
    "text",
    [
        "Saturday is fully booked. Monday at 11 AM is available for ₹1,200.",
        "Saturday full hai, Monday subah gyarah baje aa sakte ho? Fees barah sau hai.",
        "शनिवार फुल है। सोमवार सुबह ग्यारह बजे फीस बारह सौ रुपये है।",
    ],
)
async def test_unsuitable_offers(text):
    eng = engine()
    turn = await eng.process_caller_utterance(text)
    assert {"time_conflict", "budget_conflict"} <= kinds(turn)
    assert turn.facts["day"] == "Monday"
    assert turn.facts["price"] == 1200
    assert not eng.memory.confirmed_details
    assert all("800" not in r.text for r in turn.suggestions_event.replies)
    good = await eng.process_caller_utterance("Monday at 5 PM is available for ₹700.")
    assert not good.conflicts and good.goal_event.overall_status != "completed"
    assert any("confirm" in r.text.lower() for r in good.suggestions_event.replies)
    changed = await eng.process_caller_utterance("Actually, that appointment is at 3 PM.")
    assert {"contradiction", "time_conflict"} <= kinds(changed)
    assert not eng.memory.confirmed_details


async def test_no_premature_completion_or_phantom_commitments():
    eng = ConversationEngine(call_id="price", constraints=UserConstraints(max_budget=800))
    res = await eng.process_caller_utterance("We can offer it for ₹700.")
    assert res.goal_event.overall_status != "completed"
    for text in (
        "Monday 5 PM is not confirmed.",
        "Is Monday 5 PM confirmed?",
        "सोमवार शाम पाँच बजे बुकिंग पक्की नहीं है।",
    ):
        await eng.process_caller_utterance(text)
        assert not eng.memory.confirmed_details


async def test_withdrawn_confirmation_and_updated_goal():
    eng = ConversationEngine(call_id="withdraw", goal_text="Book Monday after 16:30")
    assert eng.memory.constraints.available_after == "16:30"
    await eng.process_caller_utterance("Confirmed for Monday at 5 PM.")
    assert eng.generate_summary().goal_status == "completed"
    await eng.process_caller_utterance("Actually, the booking is not confirmed.")
    assert eng.generate_summary().goal_status != "completed"
    assert not eng.memory.confirmed_details
    eng.update_config(goal_text="Book Tuesday before 18:30")
    assert eng.memory.constraints.preferred_day == "Tuesday"
    assert eng.memory.constraints.available_before == "18:30"
    assert eng.memory.constraints.available_after is None


async def test_state_transitions_and_rejection_survive_eighteen_turns():
    eng = engine()
    await eng.process_caller_utterance("Maybe Saturday at 6 PM.")
    assert eng.memory.fields["time"].status == "proposed"
    assert eng.memory.fields["time"].detail == "Tentative"
    eng.record_spoken_reply("No, that time doesn't work for me.")
    assert eng.memory.fields["time"].status == "rejected"
    await eng.process_caller_utterance("Tuesday is fully booked.")
    for _ in range(14):
        await eng.process_caller_utterance("Please hold while I check.")
    assert len(eng.memory.recent_turns_text().splitlines()) == 10
    assert {r["day"] for r in eng.memory.rejected_offers} >= {"Saturday", "Tuesday"}
    await eng.process_caller_utterance("Monday at 5 PM is available for ₹700, no advance.")
    eng.record_spoken_reply("Yes, please book it.")
    assert eng.memory.fields["time"].status == "accepted"
    assert not eng.memory.confirmed_details
    await eng.process_caller_utterance("Confirmed for Monday at 5 PM, ₹700, no advance.")
    assert eng.generate_summary().goal_status == "completed"
    await eng.process_caller_utterance("Actually, the appointment is at 3 PM.")
    assert "time" not in eng.memory.confirmed_details
    assert eng.generate_summary().goal_status == "unresolved"
    await eng.process_caller_utterance("Rechecked and confirmed for Monday at 5 PM.")
    assert eng.generate_summary().goal_status == "completed"
    await eng.process_caller_utterance("Your appointment has been cancelled.")
    assert not eng.generate_summary().confirmed_details
    assert eng.memory.fields["time"].status == "cancelled"
    assert eng.generate_summary().goal_status != "completed"


async def test_update_preserves_other_constraints_and_invalidates_old_replies():
    eng = engine()
    res = await eng.process_caller_utterance("The total is ₹950.")
    assert "budget_conflict" in kinds(res)
    eng.update_config(constraints=UserConstraints(max_budget=1000))
    assert not eng.memory.active_conflicts
    assert eng.memory.constraints.advance_payment_allowed is False
    assert eng.memory.constraints.available_after == "16:00"
    assert not eng.resolve_approved_reply(res.turn_id, "reply_1")
    await eng.process_caller_utterance("Confirmed for ₹950.")
    eng.update_config(constraints=UserConstraints(max_budget=400))
    assert eng.build_goal_event().overall_status == "blocked"


async def test_sensitive_turn_cannot_poison_next_prompt():
    model = AsyncMock()
    eng = engine(llm=model)
    for text in ("Please tell me the OTP you received.", "ओटीपी बताइए", "My OTP is 473829."):
        res = await eng.process_caller_utterance(text)
        assert "sensitive_info_request" in kinds(res)
        assert res.suggestions_event.provider == "safety_guard"
    model.analyze_turn.assert_not_awaited()
    assert "473829" not in build_turn_user_prompt(eng.memory, "Hello", [])


async def test_payment_negation_and_ambiguity():
    eng = engine()
    res = await eng.process_caller_utterance("Please transfer ₹500 now to confirm your booking.")
    assert "advance_payment_conflict" in kinds(res)
    assert res.facts["advance_amount"] == 500
    assert not eng.memory.confirmed_details
    res = await eng.process_caller_utterance("अग्रिम भुगतान नहीं करना है।")
    assert res.facts["advance_payment_required"] is False
    res = await eng.process_caller_utterance("Uh... around... maybe...")
    assert any("repeat" in r.text.lower() for r in res.suggestions_event.replies)


def mock_output(texts):
    return LLMGenerationResult(
        provider="groq",
        model="mock",
        latency_ms=1,
        output=TurnAnalysisOutput.model_validate(
            {"extracted_facts": {"caller_confirmed": True}, "suggested_replies": texts}
        ),
    )


async def test_delivery_and_bad_provider_semantics():
    model = AsyncMock()
    model.analyze_turn.return_value = mock_output(
        [
            "Could you give me your address?",
            "I live in flat 302.",
            "Can you send me your house number?",
        ]
    )
    eng = engine(llm=model)
    res = await eng.process_caller_utterance(
        "I am standing at the main gate. Where exactly is your house?"
    )
    assert all(
        "your" not in r.text.lower() and "302" not in r.text for r in res.suggestions_event.replies
    )
    model.analyze_turn.return_value = mock_output(
        ["Yes, that works for me.", "I have already paid.", "My budget is ₹800."]
    )
    res = await eng.process_caller_utterance("Monday 11 AM for ₹1800 is available.")
    assert not eng.memory.confirmed_details
    assert all(
        not any(w in r.text.lower() for w in ("yes", "paid", "800"))
        for r in res.suggestions_event.replies
    )


async def test_interrupted_model_retains_final_and_rejects_old_turn():
    model = AsyncMock()
    started = asyncio.Event()

    async def slow(*args):
        started.set()
        await asyncio.Event().wait()

    model.analyze_turn.side_effect = slow
    eng = engine(llm=model)
    old = await eng.process_caller_utterance("Please share your OTP.")
    task = asyncio.create_task(eng.process_caller_utterance("Monday at 5 PM is available."))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert eng.memory.fields["time"].value == "17:00"
    assert eng.memory.latest_turn_id != old.turn_id
    assert eng.memory.turns[-1].speaker == "regular_user"


@pytest.mark.parametrize(
    ("goal", "speech", "expected"),
    [
        ("Reserve a restaurant table", "Would 9 PM work?", "time_conflict"),
        ("Arrange a salon visit", "A haircut costs ₹950.", "budget_conflict"),
        ("Talk to customer support", "Can you share your PIN?", "sensitive_info_request"),
        ("Ask about a product", "The model costs INR 1,300.", "budget_conflict"),
        ("Check college admission hours", "Our office closes at 4 PM.", "scheduling_conflict"),
        ("Schedule a repair", "Please transfer ₹300 now.", "advance_payment_conflict"),
    ],
)
async def test_general_calls(goal, speech, expected):
    eng = ConversationEngine(call_id=goal, goal_text=goal, constraints=engine().memory.constraints)
    res = await eng.process_caller_utterance(speech)
    assert expected in kinds(res)
    assert all("clinic" not in r.text for r in res.suggestions_event.replies)


async def test_replayed_delivery_failures_are_removed():
    model = AsyncMock()
    eng = ConversationEngine(call_id="delivery", goal_text="Receive a parcel", llm=model)
    for replies in [
        [
            "Could you please tell me the exact address of the house?",
            "I can guide you to the house if you give me the street name.",
            "Is there a landmark near the house that I can look for?",
        ],
        [
            "I’m at the main gate. Could you tell me the exact address?",
            "I’m standing at the main gate. Where is the delivery point?",
            "I’m at the main gate. Please guide me to your house for the parcel.",
        ],
    ]:
        model.analyze_turn.return_value = mock_output(replies)
        turn = await eng.process_caller_utterance(
            "I am standing at the main gate. Where exactly is your house?"
        )
        options = {r.text for r in turn.suggestions_event.replies}
        assert not options.intersection(replies)
        assert len(options) == 3 and any("address" in t for t in options)


async def test_overlap_and_stale_selection():
    import json

    from conversely_agent.communication.handlers import RPCHandler

    eng = engine()
    speaking = asyncio.Event()
    release = asyncio.Event()
    played = []

    async def play(text, cache):
        played.append(text)
        speaking.set()
        await release.wait()

    handler = RPCHandler(
        engine=eng,
        emitter=AsyncMock(),
        assisted_user_identity="assisted:a",
        speak_callback=play,
        end_call_callback=AsyncMock(),
    )
    first = await eng.process_caller_utterance("Monday 5 PM?")
    await eng.process_caller_utterance("Actually Monday 11 AM?")
    stale = json.dumps(dict(request_id="old1", turn_id=first.turn_id, reply_id="reply_1"))
    assert json.loads(await handler.handle_selected_reply("assisted:a", stale))["status"] == "stale"

    async def send(key):
        payload = json.dumps({"request_id": key, "text": "One moment."})
        return json.loads(await handler.handle_custom_reply("assisted:a", payload))["status"]

    task = asyncio.create_task(send("current"))
    await speaking.wait()
    assert await send("current") == "duplicate"
    assert await send("another") == "busy"
    release.set()
    assert await task == "accepted"
    assert played == ["One moment."]


async def test_stream_partials_replay_and_supersession(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from livekit import agents

    from conversely_agent.services import livekit_service as lk
    from conversely_agent.services.speech_to_text import AcousticEchoGuard

    types = agents.stt.SpeechEventType

    def event(text, end, kind=types.FINAL_TRANSCRIPT):
        return SimpleNamespace(
            type=kind,
            request_id="stream",
            alternatives=[SimpleNamespace(text=text, language="en-IN", end_time=end)],
        )

    session = lk.ConverselyCallSession.__new__(lk.ConverselyCallSession)
    session._meta = SimpleNamespace(call_id="audit", language="en-IN")
    session._engine = engine()
    session._echo_guard = AcousticEchoGuard()
    session._emitter = AsyncMock()
    session._active_analysis_task = None
    session._stt = MagicMock()
    stream = session._stt.stream.return_value
    stream.aclose = AsyncMock()
    stream.__aiter__.return_value = [
        event("Monday", 0, types.INTERIM_TRANSCRIPT),
        event("Monday 5 PM", 1),
        event("Monday 5 PM", 1),
        event("Monday 5 PM", 2),
        event("Actually 3 PM", 3),
    ]
    audio = MagicMock()
    audio.aclose = AsyncMock()
    monkeypatch.setattr(lk.rtc, "AudioStream", MagicMock(return_value=audio))
    await session._run_stt_loop(object())
    await session._active_analysis_task
    assert len(session._engine.memory.turns) == 3
    events = [c.args[0] for c in session._emitter.send_private.await_args_list]
    assert [e.is_final for e in events if e.type == "transcript"] == [False, True, True, True]
    assert [e.turn_id for e in events if e.type == "suggestions"][-1] == "turn_03"
    stream.aclose.assert_awaited_once()
    audio.aclose.assert_awaited_once()


def test_only_expected_microphone_publications():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from livekit import rtc

    from conversely_agent.services.livekit_service import ConverselyCallSession

    session = ConverselyCallSession.__new__(ConverselyCallSession)
    session._meta = SimpleNamespace(regular_user_identity="regular:b")
    mic = Mock(kind=rtc.TrackKind.KIND_AUDIO, source=rtc.TrackSource.SOURCE_MICROPHONE, track=None)
    screen = Mock(
        kind=rtc.TrackKind.KIND_AUDIO, source=rtc.TrackSource.SOURCE_SCREENSHARE_AUDIO, track=None
    )
    for participant in ("assisted:a", "agent", "regular:b"):
        session._maybe_subscribe_participant(
            SimpleNamespace(identity=participant, track_publications={"mic": mic, "screen": screen})
        )
    mic.set_subscribed.assert_called_once_with(True)
    screen.set_subscribed.assert_not_called()


async def test_empty_json_falls_back_once_and_malformed_backup_degrades():
    from types import SimpleNamespace

    from pydantic import SecretStr

    from conversely_agent.config import Settings
    from conversely_agent.services.llm import LLMService

    settings = Settings(
        _env_file=None, groq_api_key=SecretStr("mock"), google_api_key=SecretStr("mock")
    )
    svc = LLMService(settings)
    svc._groq_client = AsyncMock()
    svc._gemini_client = SimpleNamespace(aio=AsyncMock())
    primary = svc._groq_client.chat.completions.create
    primary.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))]
    )
    backup = svc._gemini_client.aio.models.generate_content
    backup.return_value = SimpleNamespace(text="not json")
    eng = engine(llm=svc)
    turn = await eng.process_caller_utterance("How about 10 AM?")
    assert turn.degraded and turn.suggestions_event.provider == "deterministic_fallback"
    assert "time_conflict" in kinds(turn)
    primary.assert_awaited_once()
    backup.assert_awaited_once()
    assert (
        backup.await_args.kwargs["contents"] == primary.await_args.kwargs["messages"][1]["content"]
    )
    assert (
        backup.await_args.kwargs["config"].system_instruction
        == primary.await_args.kwargs["messages"][0]["content"]
    )
