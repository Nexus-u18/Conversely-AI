"""Comprehensive offline integration tests for Conversely API (FastAPI + SQLite + LiveKit bridge)."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
AGENT_SRC = BACKEND_DIR.parent / "agent" / "src"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(AGENT_SRC) not in sys.path:
    sys.path.insert(0, str(AGENT_SRC))

import db  # noqa: E402
import livekit_bridge  # noqa: E402
import main as api_main  # noqa: E402


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_conversely.db"
    monkeypatch.setenv("CONVERSELY_DB_PATH", str(db_file))
    monkeypatch.setenv("LIVEKIT_URL", "wss://test.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "APITEST123456")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "SECRET_VALUE_FOR_UNIT_TESTS_ONLY_123456")
    monkeypatch.setenv("LIVEKIT_AGENT_NAME", "conversely-agent")
    monkeypatch.setenv("AGENT_SHARED_SECRET", "test-agent-shared-secret")
    db.init_db(db_file)

    dispatches: list[dict] = []
    deleted_rooms: list[str] = []

    async def fake_dispatch(*, room_name: str, metadata_json: str) -> str:
        dispatches.append({"room_name": room_name, "metadata": json.loads(metadata_json), "raw": metadata_json})
        return f"disp_{len(dispatches)}"

    async def fake_delete_room(room_name: str) -> None:
        deleted_rooms.append(room_name)

    monkeypatch.setattr(api_main, "dispatch_agent", fake_dispatch)
    monkeypatch.setattr(api_main, "delete_room_safely", fake_delete_room)
    monkeypatch.setattr(livekit_bridge, "delete_room_safely", fake_delete_room)

    client = TestClient(api_main.app)

    def seed_user(user_id: str, phone: str, name: str) -> str:
        tok = f"tok_{user_id}"
        with db.get_connection(db_file) as conn:
            conn.execute(
                "INSERT INTO users (id, phone_number, display_name, bio, avatar_url, created_at) VALUES (?, ?, ?, NULL, NULL, ?)",
                (user_id, phone, name, "2026-12-24T00:00:00Z"),
            )
            conn.execute("INSERT INTO user_settings (user_id) VALUES (?)", (user_id,))
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (tok, user_id, int(time.time())),
            )
            conn.commit()
        return tok

    return {
        "client": client,
        "db_file": db_file,
        "dispatches": dispatches,
        "deleted_rooms": deleted_rooms,
        "seed_user": seed_user,
    }


def test_health_exposes_livekit_readiness(test_env) -> None:
    r = test_env["client"].get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["livekitConfigured"] is True
    assert body["agentName"] == "conversely-agent"
    assert body["summaryCallbackConfigured"] is True


def test_otp_verify_rejects_wrong_code(test_env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_main, "twilio_verify_configured", lambda: False)
    monkeypatch.setattr(api_main, "twilio_sms_configured", lambda: True)
    with db.get_connection(test_env["db_file"]) as conn:
        conn.execute(
            "INSERT INTO otp_challenges (id, phone_number, code_hash, expires_at, verified) VALUES (?, ?, ?, ?, 0)",
            ("ch_1", "+919999999999", api_main.hash_code("123456"), int(time.time()) + 300),
        )
        conn.commit()

    bad = test_env["client"].post("/auth/otp/verify", json={"phoneNumber": "+919999999999", "code": "000000"})
    assert bad.status_code == 400

    good = test_env["client"].post("/auth/otp/verify", json={"phoneNumber": "+919999999999", "code": "123456"})
    assert good.status_code == 200
    assert "accessToken" in good.json()


def test_user_search_respects_discoverability_privacy(test_env) -> None:
    c = test_env["client"]
    tok_a = test_env["seed_user"]("u_a", "+919800000001", "Alice")
    tok_b = test_env["seed_user"]("u_b", "+919800000002", "Bob")

    found = c.get("/users/search?phone=%2B919800000002", headers={"Authorization": f"Bearer {tok_a}"})
    assert found.status_code == 200
    assert found.json()["registered"] is True

    # Bob disables phone discoverability
    p = c.patch("/settings/privacy", json={"discoverableByPhone": False}, headers={"Authorization": f"Bearer {tok_b}"})
    assert p.status_code == 200
    assert p.json()["discoverableByPhone"] is False

    hidden = c.get("/users/search?phone=%2B919800000002", headers={"Authorization": f"Bearer {tok_a}"})
    assert hidden.status_code == 200
    assert hidden.json()["registered"] is False


def test_full_assisted_call_lifecycle_single_dispatch_and_summary_privacy(test_env) -> None:
    c = test_env["client"]
    dispatches = test_env["dispatches"]
    tok_a = test_env["seed_user"]("u_a", "+919800000011", "Srishti")
    tok_b = test_env["seed_user"]("u_b", "+919800000022", "Clinic")
    tok_x = test_env["seed_user"]("u_x", "+919800000033", "Outsider")

    # 1. Initiate call with extended constraints preserving 0 and False!
    init_res = c.post(
        "/calls/token",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "recipientId": "u_b",
            "mode": "ai_assisted",
            "goalText": "Book dentist on Saturday after 4 PM",
            "language": "en-IN",
            "purpose": "appointment",
            "openingMessage": "Hello, I would like to book an appointment.",
            "constraints": {
                "preferredDay": "Saturday",
                "availableAfter": "16:00",
                "maxBudget": 0,
                "advancePaymentAllowed": False,
                "privateNotes": ["do not share code"],
            },
        },
    )
    assert init_res.status_code == 200
    call = init_res.json()
    call_id = call["callId"]
    assert call["participantIdentity"] == "assisted:u_a"
    assert call["token"]
    assert len(dispatches) == 0  # Dispatched on accept, not ringing

    # 2. Duplicate initiate deduplicates to same call_id
    dup_res = c.post(
        "/calls/token",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"recipientId": "u_b", "mode": "ai_assisted", "aiInstructions": "Book dentist"},
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["callId"] == call_id

    # 3. Incoming call visible to recipient only
    inc = c.get("/calls/incoming", headers={"Authorization": f"Bearer {tok_b}"})
    assert inc.status_code == 200
    assert [x["id"] for x in inc.json()] == [call_id]

    # 4. Caller/outsider cannot accept
    assert c.post(f"/calls/{call_id}/accept", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 403
    assert c.post(f"/calls/{call_id}/accept", headers={"Authorization": f"Bearer {tok_x}"}).status_code == 403

    # 5. Recipient accepts -> dispatches EXACTLY ONE agent (even on retry!)
    acc1 = c.post(f"/calls/{call_id}/accept", headers={"Authorization": f"Bearer {tok_b}"})
    assert acc1.status_code == 200
    assert acc1.json()["participantIdentity"] == "regular:u_b"
    assert acc1.json()["agentDispatched"] is True
    assert len(dispatches) == 1

    acc2 = c.post(f"/calls/{call_id}/accept", headers={"Authorization": f"Bearer {tok_b}"})
    assert acc2.status_code == 200
    assert len(dispatches) == 1  # Single dispatch guaranteed!

    # 6. Validate metadata directly against actual conversely_agent Pydantic schema!
    from conversely_agent.communication.schemas import CallDispatchMetadata

    parsed = CallDispatchMetadata.model_validate(dispatches[0]["metadata"])
    assert parsed.call_id == call_id
    assert parsed.assisted_user_identity == "assisted:u_a"
    assert parsed.regular_user_identity == "regular:u_b"
    assert parsed.constraints.max_budget == 0.0
    assert parsed.constraints.advance_payment_allowed is False

    # 7. Summary callback auth & idempotency
    summary_payload = {
        "call_id": call_id,
        "goal": "Book dentist on Saturday after 4 PM",
        "goal_status": "unresolved",
        "confirmed_details": {"day": "Monday"},
        "disputed_items": [{"field": "time", "previous_confirmed": "18:00", "new_value": "15:00"}],
        "unresolved_items": ["Disputed time"],
        "next_steps": ["Verify time"],
    }
    assert c.post(f"/api/internal/calls/{call_id}/summary", json=summary_payload).status_code == 401
    assert c.post(
        f"/api/internal/calls/{call_id}/summary",
        json=summary_payload,
        headers={"X-Agent-Secret": "wrong"},
    ).status_code == 401

    saved1 = c.post(
        f"/api/internal/calls/{call_id}/summary",
        json=summary_payload,
        headers={"X-Agent-Secret": "test-agent-shared-secret"},
    )
    assert saved1.status_code == 200 and saved1.json()["stored"] is True
    # Retry idempotency
    saved2 = c.post(
        f"/api/internal/calls/{call_id}/summary",
        json=summary_payload,
        headers={"X-Agent-Secret": "test-agent-shared-secret"},
    )
    assert saved2.status_code == 200 and saved2.json()["stored"] is True

    # 8. Summary privacy: ONLY assisted user (caller) may read ai_assisted summary
    assert c.get(f"/calls/{call_id}/summary", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 403
    assert c.get(f"/calls/{call_id}/summary", headers={"Authorization": f"Bearer {tok_x}"}).status_code == 403
    got = c.get(f"/calls/{call_id}/summary", headers={"Authorization": f"Bearer {tok_a}"})
    assert got.status_code == 200
    assert got.json()["goalStatus"] == "unresolved"
    assert got.json()["confirmedDetails"] == {"day": "Monday"}

    # 9. End call & history
    ended = c.post(f"/calls/{call_id}/end", headers={"Authorization": f"Bearer {tok_a}"})
    assert ended.status_code == 200
    assert ended.json()["status"] == "completed"
    assert f"call-{call_id}" in test_env["deleted_rooms"]

    hist = c.get("/calls", headers={"Authorization": f"Bearer {tok_a}"})
    assert hist.status_code == 200
    assert hist.json()[0]["hasTranscript"] is True
    assert hist.json()[0]["direction"] == "outgoing"


def test_allow_ai_calls_and_summary_privacy_flags(test_env) -> None:
    c = test_env["client"]
    tok_a = test_env["seed_user"]("u_1", "+919811111111", "A")
    tok_b = test_env["seed_user"]("u_2", "+919822222222", "B")

    c.patch("/settings/privacy", json={"allowAiCalls": False}, headers={"Authorization": f"Bearer {tok_b}"})
    blocked = c.post(
        "/calls/token",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"recipientId": "u_2", "mode": "ai_assisted", "aiInstructions": "Hello"},
    )
    assert blocked.status_code == 403

    # Caller disables saving transcripts/summaries
    c.patch("/settings/privacy", json={"allowAiCalls": True}, headers={"Authorization": f"Bearer {tok_b}"})
    c.patch("/settings/privacy", json={"saveCallTranscripts": False}, headers={"Authorization": f"Bearer {tok_a}"})
    created = c.post(
        "/calls/token",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"recipientId": "u_2", "mode": "ai_assisted", "aiInstructions": "Hello"},
    )
    cid = created.json()["callId"]
    saved = c.post(
        f"/api/internal/calls/{cid}/summary",
        json={"goal": "Hello", "goal_status": "incomplete"},
        headers={"X-Agent-Secret": "test-agent-shared-secret"},
    )
    assert saved.status_code == 200
    assert saved.json()["stored"] is False


def test_reject_and_cancel_call_cleanup(test_env) -> None:
    c = test_env["client"]
    tok_a = test_env["seed_user"]("u_c1", "+919833333331", "C1")
    tok_b = test_env["seed_user"]("u_c2", "+919833333332", "C2")

    r1 = c.post(
        "/calls/token",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"recipientId": "u_c2", "mode": "direct"},
    )
    cid1 = r1.json()["callId"]
    assert c.post(f"/calls/{cid1}/reject", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 403
    rej = c.post(f"/calls/{cid1}/reject", headers={"Authorization": f"Bearer {tok_b}"})
    assert rej.status_code == 200 and rej.json()["status"] == "declined"

    r2 = c.post(
        "/calls/token",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"recipientId": "u_c2", "mode": "direct"},
    )
    cid2 = r2.json()["callId"]
    assert c.post(f"/calls/{cid2}/cancel", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 403
    can = c.post(f"/calls/{cid2}/cancel", headers={"Authorization": f"Bearer {tok_a}"})
    assert can.status_code == 200 and can.json()["status"] == "cancelled"


def _audit_pair(env):
    caller = env["seed_user"]("caller", "+919811000001", "Test caller")
    receiver = env["seed_user"]("receiver", "+919811000002", "Test receiver")
    return ({"Authorization": f"Bearer {caller}"}, {"Authorization": f"Bearer {receiver}"})


def test_terminal_transitions_and_early_exit(test_env):
    c = test_env["client"]
    a, b = _audit_pair(test_env)
    payload = {"recipientId": "receiver", "mode": "ai_assisted"}
    cid = c.post("/calls/token", headers=a, json=payload).json()["callId"]
    assert c.post(f"/calls/{cid}/end", headers=a).json()["status"] == "cancelled"
    assert not c.get("/calls/incoming", headers=b).json()
    assert c.post(f"/calls/{cid}/accept", headers=b).status_code == 409
    assert c.post(f"/calls/{cid}/reject", headers=b).status_code == 409
    assert not test_env["dispatches"]
    cid = c.post("/calls/token", headers=a, json=payload).json()["callId"]
    assert c.post(f"/calls/{cid}/accept", headers=b).status_code == 200
    assert c.post(f"/calls/{cid}/cancel", headers=a).status_code == 409
    assert c.post(f"/calls/{cid}/reject", headers=b).status_code == 409
    assert c.post(f"/calls/{cid}/end", headers=b).json()["status"] == "completed"


def test_reject_invalid_agent_preferences_and_retry_dispatch(test_env, monkeypatch):
    from unittest.mock import AsyncMock

    c = test_env["client"]
    a, b = _audit_pair(test_env)
    base = {"recipientId": "receiver", "mode": "ai_assisted"}
    for patch in [{"tone": "x"*61}, {"constraints": {"maxBudget": "oops"}},
                  {"constraints": {"maxBudget": -1}}, {"constraints": {"advancePaymentAllowed": "false"}}]:
        assert c.post("/calls/token", headers=a, json=base | patch).status_code == 422
    cid = c.post("/calls/token", headers=a, json=base).json()["callId"]
    monkeypatch.setattr(api_main, "dispatch_agent", AsyncMock(side_effect=[TimeoutError(), "retry"]))
    assert c.post(f"/calls/{cid}/accept", headers=b).status_code == 502
    assert c.get("/calls/incoming", headers=b).json()[0]["id"] == cid
    assert c.post(f"/calls/{cid}/accept", headers=b).json()["agentDispatchId"] == "retry"


@pytest.mark.asyncio
async def test_agent_callback_to_real_asgi_and_sqlite(test_env, monkeypatch):
    from types import SimpleNamespace

    import httpx
    from pydantic import SecretStr

    from conversely_agent.communication.schemas import CallSummary
    from conversely_agent.services.backend_client import post_call_summary

    c = test_env["client"]
    a, b = _audit_pair(test_env)
    cid = c.post("/calls/token", headers=a, json={"recipientId":"receiver","mode":"ai_assisted"}).json()["callId"]
    assert c.post(f"/calls/{cid}/accept", headers=b).is_success
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(
        transport=httpx.ASGITransport(app=api_main.app), **kwargs))
    settings = SimpleNamespace(backend_base_url="http://testserver",
                               agent_shared_secret=SecretStr(api_main.agent_shared_secret()))
    summary = CallSummary(call_id=cid, goal="Appointment", goal_status="unresolved",
                          unresolved_items=["Time changed"])
    assert await post_call_summary(settings, summary)
    assert await post_call_summary(settings, summary)
    assert c.get(f"/calls/{cid}/summary", headers=a).json()["unresolvedItems"] == ["Time changed"]
    assert c.get(f"/calls/{cid}/summary", headers=b).status_code == 403
