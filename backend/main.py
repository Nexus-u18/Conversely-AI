"""Conversely API — FastAPI + SQLite + LiveKit Cloud backend.

Preserves all existing teammate authentication/profile endpoints while adding:
- User search (respecting discoverability privacy) & profile lookup
- Notification & privacy settings persistence
- Full in-app calling lifecycle (initiate, incoming, accept, reject, cancel, end, history)
- Server-side LiveKit JWT minting & idempotent single dispatch of `conversely-agent`
- Durable, secret-authenticated post-call summary callback & authorized retrieval
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import httpx
from db import DB_PATH, get_connection, init_db
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from livekit_bridge import (
    build_dispatch_metadata,
    delete_room_safely,
    dispatch_agent,
    livekit_agent_name,
    livekit_configured,
    livekit_url,
    mint_access_token,
    normalize_constraints,
    participant_identity,
)
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parent / ".env")

logger = logging.getLogger("conversely_api")

APP_SECRET = os.getenv("APP_SECRET", "dev-only-secret-change-in-prod")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "").strip()
TWILIO_VERIFY_SERVICE_SID = os.getenv("TWILIO_VERIFY_SERVICE_SID", "").strip()


def agent_shared_secret() -> str:
    return os.getenv("AGENT_SHARED_SECRET", "").strip()


def get_db_path() -> Path:
    override = os.getenv("CONVERSELY_DB_PATH", "").strip()
    return Path(override) if override else DB_PATH


def db_conn():
    return get_connection(get_db_path())


def utc_now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def normalize_phone(phone: str) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit())


def twilio_verify_configured() -> bool:
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_VERIFY_SERVICE_SID)


def twilio_sms_configured() -> bool:
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER)


def sms_configured() -> bool:
    return twilio_verify_configured() or twilio_sms_configured()


def hash_code(code: str) -> str:
    return hmac.new(APP_SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db(get_db_path())
    yield


app = FastAPI(title="Conversely API", version="0.2.0", lifespan=lifespan)

_cors_raw = os.getenv("CORS_ORIGINS", "*").strip()
_cors_origins = ["*"] if _cors_raw == "*" else [o.strip() for o in _cors_raw.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------


class OtpRequestPayload(BaseModel):
    phoneNumber: str


class OtpVerifyPayload(BaseModel):
    phoneNumber: str
    code: str
    challengeId: str | None = None


class UpdateProfilePayload(BaseModel):
    displayName: str | None = None
    bio: str | None = None


class NotificationSettingsPayload(BaseModel):
    incomingCalls: bool | None = None
    missedCalls: bool | None = None
    aiSummaries: bool | None = None
    productUpdates: bool | None = None


class PrivacySettingsPayload(BaseModel):
    discoverableByPhone: bool | None = None
    allowAiCalls: bool | None = None
    saveCallTranscripts: bool | None = None


class CallTokenRequestPayload(BaseModel):
    recipientId: str = Field(min_length=1)
    mode: Literal["direct", "ai_assisted"] = "direct"
    aiInstructions: str | None = None
    # Extended optional pre-call fields (all backwards-compatible with existing frontend)
    goalText: str | None = None
    purpose: str | None = Field(default=None, max_length=120)
    language: str = Field(default="en-IN")
    tone: str | None = Field(default=None, max_length=60)
    openingMessage: str | None = Field(default=None, max_length=500)
    additionalContext: str | None = Field(default=None, max_length=1000)
    constraints: dict[str, Any] | None = None
    dispatchImmediately: bool = False


class CallSummaryCallbackPayload(BaseModel):
    call_id: str | None = None
    goal: str = Field(default="Assistive conversation")
    goal_status: Literal["completed", "partially_completed", "incomplete", "unresolved"] = "incomplete"
    confirmed_details: dict[str, Any] = Field(default_factory=dict)
    tentative_offers: list[dict[str, Any]] = Field(default_factory=list)
    rejected_offers: list[dict[str, Any]] = Field(default_factory=list)
    disputed_items: list[dict[str, Any]] = Field(default_factory=list)
    unresolved_items: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    generated_at: str | None = None


# ---------------------------------------------------------------------------
# Auth & User Helpers
# ---------------------------------------------------------------------------


def _row_to_user(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "phoneNumber": row["phone_number"],
        "displayName": row["display_name"],
        "bio": row["bio"],
        "avatarUrl": row["avatar_url"],
        "isRegistered": True,
        "createdAt": row["created_at"],
    }


def _row_to_participant(row: Any, prefix: str = "") -> dict[str, Any]:
    return {
        "id": row[f"{prefix}id"],
        "phoneNumber": row[f"{prefix}phone_number"],
        "displayName": row[f"{prefix}display_name"],
        "avatarUrl": row[f"{prefix}avatar_url"],
    }


def get_current_user(authorization: str | None) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization token.")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing or invalid authorization token.")
    with db_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.phone_number, u.display_name, u.bio, u.avatar_url, u.created_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")
    return _row_to_user(row)


def _get_or_create_settings(conn: Any, user_id: str) -> Any:
    row = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        conn.execute("INSERT OR IGNORE INTO user_settings (user_id) VALUES (?)", (user_id,))
        conn.commit()
        row = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    return row


def _verify_agent_secret(x_agent_secret: str | None) -> None:
    expected = agent_shared_secret()
    if not expected:
        raise HTTPException(status_code=503, detail="AGENT_SHARED_SECRET is not configured on backend.")
    if not x_agent_secret or not hmac.compare_digest(x_agent_secret.strip(), expected):
        raise HTTPException(status_code=401, detail="Unauthorized agent callback.")


def _serialize_call(row: Any, current_user_id: str) -> dict[str, Any]:
    direction = "outgoing" if row["caller_id"] == current_user_id else "incoming"
    status = row["status"]
    # Map internal active/ringing statuses smoothly for existing CallHistory UI
    return {
        "id": row["id"],
        "roomName": row["room_name"],
        "caller": _row_to_participant(row, "caller_"),
        "recipient": _row_to_participant(row, "recipient_"),
        "direction": direction,
        "mode": row["mode"],
        "status": status,
        "startedAt": row["started_at"],
        "acceptedAt": row["accepted_at"],
        "endedAt": row["ended_at"],
        "durationSeconds": row["duration_seconds"],
        "hasTranscript": bool(row["has_summary"]),
        "language": row["language"],
        "agentDispatched": bool(row["agent_dispatched"]),
    }


def _fetch_call_joined(conn: Any, call_id: str) -> Any:
    return conn.execute(
        """
        SELECT
            c.*,
            cu.id AS caller_id, cu.phone_number AS caller_phone_number,
            cu.display_name AS caller_display_name, cu.avatar_url AS caller_avatar_url,
            ru.id AS recipient_id, ru.phone_number AS recipient_phone_number,
            ru.display_name AS recipient_display_name, ru.avatar_url AS recipient_avatar_url,
            CASE WHEN cs.call_id IS NOT NULL THEN 1 ELSE 0 END AS has_summary
        FROM calls c
        JOIN users cu ON cu.id = c.caller_id
        JOIN users ru ON ru.id = c.recipient_id
        LEFT JOIN call_summaries cs ON cs.call_id = c.id
        WHERE c.id = ?
        """,
        (call_id,),
    ).fetchone()


async def _ensure_agent_dispatched(call_row: Any) -> tuple[bool, str | None]:
    """Ensure exactly ONE `conversely-agent` is dispatched per `ai_assisted` call."""
    if call_row["mode"] != "ai_assisted":
        return (False, None)
    if call_row["agent_dispatched"] and call_row["agent_dispatch_id"]:
        return (True, call_row["agent_dispatch_id"])
    if not livekit_configured():
        return (False, None)

    assisted_id = participant_identity(call_row["caller_id"], mode="ai_assisted", role="caller")
    regular_id = participant_identity(call_row["recipient_id"], mode="ai_assisted", role="recipient")
    constraints = json.loads(call_row["constraints_json"] or "{}")
    metadata = build_dispatch_metadata(
        call_id=call_row["id"],
        assisted_user_identity=assisted_id,
        regular_user_identity=regular_id,
        language=call_row["language"] or "en-IN",
        goal_text=call_row["goal_text"] or "",
        constraints=constraints,
        purpose=call_row["purpose"],
        tone=call_row["tone"],
        opening_message=call_row["opening_message"],
        additional_context=call_row["additional_context"],
    )
    # Atomic claim to prevent double dispatch on concurrent retries
    with db_conn() as conn:
        cur = conn.execute(
            """
            UPDATE calls
            SET agent_dispatched = 1, updated_epoch = ?
            WHERE id = ? AND agent_dispatched = 0
            """,
            (int(time.time()), call_row["id"]),
        )
        conn.commit()
        if cur.rowcount == 0:
            existing = conn.execute(
                "SELECT agent_dispatch_id FROM calls WHERE id = ?", (call_row["id"],)
            ).fetchone()
            if not existing or not existing["agent_dispatch_id"]:
                raise HTTPException(status_code=409, detail="Agent dispatch already in progress.")
            return (True, existing["agent_dispatch_id"])

    try:
        dispatch_id = await dispatch_agent(room_name=call_row["room_name"], metadata_json=metadata)
        with db_conn() as conn:
            conn.execute(
                "UPDATE calls SET agent_dispatch_id = ?, updated_epoch = ? WHERE id = ?",
                (dispatch_id, int(time.time()), call_row["id"]),
            )
            conn.commit()
        return (True, dispatch_id)
    except Exception as exc:
        logger.warning("Agent dispatch failed for call_id=%s: %s", call_row["id"], type(exc).__name__)
        # Release claim so a retry can succeed cleanly
        with db_conn() as conn:
            conn.execute(
                "UPDATE calls SET agent_dispatched = 0, updated_epoch = ? WHERE id = ?",
                (int(time.time()), call_row["id"]),
            )
            conn.commit()
        raise HTTPException(
            status_code=502,
            detail=f"Could not dispatch AI assistant ({type(exc).__name__}). Please retry.",
        ) from exc


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@app.get("/health")
def health():
    return {
        "ok": True,
        "smsConfigured": sms_configured(),
        "livekitConfigured": livekit_configured(),
        "agentName": livekit_agent_name(),
        "summaryCallbackConfigured": bool(agent_shared_secret()),
    }


# ---------------------------------------------------------------------------
# Auth (preserved from teammate + OTP hash comparison & SMS body fixes)
# ---------------------------------------------------------------------------


@app.post("/auth/otp/request")
async def request_otp(payload: OtpRequestPayload):
    phone = payload.phoneNumber.strip()
    if len(normalize_phone(phone)) < 7:
        raise HTTPException(status_code=400, detail="Invalid mobile number.")

    if not sms_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "SMS provider is not configured on the backend. "
                "Add TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM_NUMBER "
                "(or TWILIO_VERIFY_SERVICE_SID) to backend/.env."
            ),
        )

    challenge_id = str(uuid.uuid4())
    expires_at = int(time.time()) + 300

    if twilio_verify_configured():
        url = f"https://verify.twilio.com/v2/Services/{TWILIO_VERIFY_SERVICE_SID}/Verifications"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                data={"To": phone, "Channel": "sms"},
                auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
            )
        if resp.status_code >= 400:
            err_msg = resp.json().get("message", "Failed to send SMS verification code.")
            raise HTTPException(status_code=502, detail=err_msg)
        code_hash = hash_code(challenge_id)
    else:
        otp_code = f"{secrets.randbelow(1000000):06d}"
        url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                data={
                    "To": phone,
                    "From": TWILIO_FROM_NUMBER,
                    "Body": f"Your Conversely AI verification code is: {otp_code}",
                },
                auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
            )
        if resp.status_code >= 400:
            err_msg = resp.json().get("message", "Failed to send SMS verification code.")
            raise HTTPException(status_code=502, detail=err_msg)
        code_hash = hash_code(otp_code)

    with db_conn() as conn:
        conn.execute(
            "INSERT INTO otp_challenges (id, phone_number, code_hash, expires_at, verified) VALUES (?, ?, ?, ?, 0)",
            (challenge_id, phone, code_hash, expires_at),
        )
        conn.commit()

    return {"challengeId": challenge_id}


@app.post("/auth/otp/verify")
async def verify_otp(payload: OtpVerifyPayload):
    phone = payload.phoneNumber.strip()
    code = payload.code.strip()
    if len(code) < 4:
        raise HTTPException(status_code=400, detail="Invalid verification code.")

    if not sms_configured():
        raise HTTPException(status_code=503, detail="SMS provider is not configured on the backend.")

    if twilio_verify_configured():
        url = f"https://verify.twilio.com/v2/Services/{TWILIO_VERIFY_SERVICE_SID}/VerificationCheck"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                data={"To": phone, "Code": code},
                auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
            )
        if resp.status_code >= 400:
            raise HTTPException(status_code=400, detail="Verification code check failed.")
        data = resp.json()
        if data.get("status") != "approved":
            raise HTTPException(status_code=400, detail="Incorrect or expired verification code.")
    else:
        now = int(time.time())
        expected_hash = hash_code(code)
        with db_conn() as conn:
            row = conn.execute(
                """
                SELECT id, code_hash, expires_at, verified
                FROM otp_challenges
                WHERE phone_number = ? AND verified = 0
                ORDER BY expires_at DESC
                LIMIT 1
                """,
                (phone,),
            ).fetchone()
            if not row or row["expires_at"] < now:
                raise HTTPException(status_code=400, detail="Verification code expired. Please request a new one.")
            if not hmac.compare_digest(expected_hash, row["code_hash"]):
                raise HTTPException(status_code=400, detail="Incorrect verification code.")
            conn.execute("UPDATE otp_challenges SET verified = 1 WHERE id = ?", (row["id"],))
            conn.commit()

    now_iso = utc_now_iso()
    access_token = secrets.token_urlsafe(32)

    with db_conn() as conn:
        existing = conn.execute(
            "SELECT id, phone_number, display_name, bio, avatar_url, created_at FROM users WHERE phone_number = ?",
            (phone,),
        ).fetchone()

        if existing:
            user_id = existing["id"]
            user = _row_to_user(existing)
        else:
            user_id = str(uuid.uuid4())
            conn.execute(
                "INSERT INTO users (id, phone_number, display_name, bio, avatar_url, created_at) VALUES (?, ?, NULL, NULL, NULL, ?)",
                (user_id, phone, now_iso),
            )
            conn.execute("INSERT OR IGNORE INTO user_settings (user_id) VALUES (?)", (user_id,))
            user = {
                "id": user_id,
                "phoneNumber": phone,
                "displayName": None,
                "bio": None,
                "avatarUrl": None,
                "isRegistered": True,
                "createdAt": now_iso,
            }

        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (access_token, user_id, int(time.time())),
        )
        conn.commit()

    return {"accessToken": access_token, "user": user}


@app.post("/auth/logout")
def logout(authorization: str | None = Header(default=None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        with db_conn() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
    return {"success": True}


# ---------------------------------------------------------------------------
# Users & Profile
# ---------------------------------------------------------------------------


@app.get("/users/search")
def search_users(
    phone: str = Query(..., min_length=4),
    authorization: str | None = Header(default=None),
):
    get_current_user(authorization)
    query_digits = normalize_phone(phone)
    if len(query_digits) < 7:
        raise HTTPException(status_code=400, detail="Enter a valid mobile number.")

    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.phone_number, u.display_name, u.bio, u.avatar_url, u.created_at,
                   COALESCE(s.discoverable_by_phone, 1) AS discoverable
            FROM users u
            LEFT JOIN user_settings s ON s.user_id = u.id
            """
        ).fetchall()

    matched = None
    for row in rows:
        if row["discoverable"] and normalize_phone(row["phone_number"]) == query_digits:
            matched = row
            break

    return {
        "phoneNumber": phone.strip(),
        "registered": matched is not None,
        "user": _row_to_user(matched) if matched else None,
    }


@app.patch("/users/me")
def update_me(payload: UpdateProfilePayload, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        conn.execute(
            "UPDATE users SET display_name = COALESCE(?, display_name), bio = COALESCE(?, bio) WHERE id = ?",
            (payload.displayName, payload.bio, user["id"]),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, phone_number, display_name, bio, avatar_url, created_at FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
    return _row_to_user(row)


@app.get("/users/{user_id}")
def get_user_by_id(user_id: str, authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with db_conn() as conn:
        row = conn.execute(
            "SELECT id, phone_number, display_name, bio, avatar_url, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    return _row_to_user(row)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


@app.get("/settings/notifications")
def get_notification_settings(authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        row = _get_or_create_settings(conn, user["id"])
    return {
        "incomingCalls": bool(row["incoming_calls"]),
        "missedCalls": bool(row["missed_calls"]),
        "aiSummaries": bool(row["ai_summaries"]),
        "productUpdates": bool(row["product_updates"]),
    }


@app.patch("/settings/notifications")
def update_notification_settings(
    payload: NotificationSettingsPayload,
    authorization: str | None = Header(default=None),
):
    user = get_current_user(authorization)
    with db_conn() as conn:
        _get_or_create_settings(conn, user["id"])
        conn.execute(
            """
            UPDATE user_settings
            SET incoming_calls = COALESCE(?, incoming_calls),
                missed_calls = COALESCE(?, missed_calls),
                ai_summaries = COALESCE(?, ai_summaries),
                product_updates = COALESCE(?, product_updates)
            WHERE user_id = ?
            """,
            (
                None if payload.incomingCalls is None else int(payload.incomingCalls),
                None if payload.missedCalls is None else int(payload.missedCalls),
                None if payload.aiSummaries is None else int(payload.aiSummaries),
                None if payload.productUpdates is None else int(payload.productUpdates),
                user["id"],
            ),
        )
        conn.commit()
        row = _get_or_create_settings(conn, user["id"])
    return {
        "incomingCalls": bool(row["incoming_calls"]),
        "missedCalls": bool(row["missed_calls"]),
        "aiSummaries": bool(row["ai_summaries"]),
        "productUpdates": bool(row["product_updates"]),
    }


@app.get("/settings/privacy")
def get_privacy_settings(authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        row = _get_or_create_settings(conn, user["id"])
    return {
        "discoverableByPhone": bool(row["discoverable_by_phone"]),
        "allowAiCalls": bool(row["allow_ai_calls"]),
        "saveCallTranscripts": bool(row["save_call_transcripts"]),
    }


@app.patch("/settings/privacy")
def update_privacy_settings(
    payload: PrivacySettingsPayload,
    authorization: str | None = Header(default=None),
):
    user = get_current_user(authorization)
    with db_conn() as conn:
        _get_or_create_settings(conn, user["id"])
        conn.execute(
            """
            UPDATE user_settings
            SET discoverable_by_phone = COALESCE(?, discoverable_by_phone),
                allow_ai_calls = COALESCE(?, allow_ai_calls),
                save_call_transcripts = COALESCE(?, save_call_transcripts)
            WHERE user_id = ?
            """,
            (
                None if payload.discoverableByPhone is None else int(payload.discoverableByPhone),
                None if payload.allowAiCalls is None else int(payload.allowAiCalls),
                None if payload.saveCallTranscripts is None else int(payload.saveCallTranscripts),
                user["id"],
            ),
        )
        conn.commit()
        row = _get_or_create_settings(conn, user["id"])
    return {
        "discoverableByPhone": bool(row["discoverable_by_phone"]),
        "allowAiCalls": bool(row["allow_ai_calls"]),
        "saveCallTranscripts": bool(row["save_call_transcripts"]),
    }


# ---------------------------------------------------------------------------
# In-App Calling & LiveKit Cloud Agent Integration
# ---------------------------------------------------------------------------


@app.get("/calls")
def list_calls(authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                c.*,
                cu.id AS caller_id, cu.phone_number AS caller_phone_number,
                cu.display_name AS caller_display_name, cu.avatar_url AS caller_avatar_url,
                ru.id AS recipient_id, ru.phone_number AS recipient_phone_number,
                ru.display_name AS recipient_display_name, ru.avatar_url AS recipient_avatar_url,
                CASE WHEN cs.call_id IS NOT NULL THEN 1 ELSE 0 END AS has_summary
            FROM calls c
            JOIN users cu ON cu.id = c.caller_id
            JOIN users ru ON ru.id = c.recipient_id
            LEFT JOIN call_summaries cs ON cs.call_id = c.id
            WHERE c.caller_id = ? OR c.recipient_id = ?
            ORDER BY c.created_epoch DESC
            LIMIT 100
            """,
            (user["id"], user["id"]),
        ).fetchall()
    return [_serialize_call(r, user["id"]) for r in rows]


@app.get("/calls/incoming")
def get_incoming_calls(authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    cutoff = int(time.time()) - 90  # Ignore stale ringing calls older than 90s
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                c.*,
                cu.id AS caller_id, cu.phone_number AS caller_phone_number,
                cu.display_name AS caller_display_name, cu.avatar_url AS caller_avatar_url,
                ru.id AS recipient_id, ru.phone_number AS recipient_phone_number,
                ru.display_name AS recipient_display_name, ru.avatar_url AS recipient_avatar_url,
                CASE WHEN cs.call_id IS NOT NULL THEN 1 ELSE 0 END AS has_summary
            FROM calls c
            JOIN users cu ON cu.id = c.caller_id
            JOIN users ru ON ru.id = c.recipient_id
            LEFT JOIN call_summaries cs ON cs.call_id = c.id
            WHERE c.recipient_id = ? AND c.status = 'ringing' AND c.created_epoch >= ?
            ORDER BY c.created_epoch DESC
            """,
            (user["id"], cutoff),
        ).fetchall()
    return [_serialize_call(r, user["id"]) for r in rows]


@app.post("/calls/token")
async def create_call_token(
    payload: CallTokenRequestPayload,
    authorization: str | None = Header(default=None),
):
    caller = get_current_user(authorization)
    if not livekit_configured():
        raise HTTPException(
            status_code=503,
            detail="LiveKit is not configured on the backend. Add LIVEKIT_URL, LIVEKIT_API_KEY, and LIVEKIT_API_SECRET to backend/.env.",
        )

    if payload.recipientId == caller["id"]:
        raise HTTPException(status_code=400, detail="You cannot call yourself.")

    try:
        constraints = normalize_constraints(payload.constraints)
        budget = constraints.get("max_budget", 0)
        if not math.isfinite(budget) or budget < 0:
            raise ValueError
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail="Invalid call preferences.") from exc

    with db_conn() as conn:
        recipient = conn.execute(
            "SELECT id, phone_number, display_name, bio, avatar_url, created_at FROM users WHERE id = ?",
            (payload.recipientId,),
        ).fetchone()
        if not recipient:
            raise HTTPException(status_code=404, detail="Recipient user not found.")

        rec_settings = _get_or_create_settings(conn, payload.recipientId)
        if payload.mode == "ai_assisted" and not bool(rec_settings["allow_ai_calls"]):
            raise HTTPException(status_code=403, detail="This user has disabled AI-assisted calls.")

        now_epoch = int(time.time())
        now_iso = utc_now_iso()

        # Deduplicate duplicate initiate requests within 20 seconds for same pair/mode
        recent = conn.execute(
            """
            SELECT * FROM calls
            WHERE caller_id = ? AND recipient_id = ? AND mode = ?
              AND status IN ('ringing', 'active') AND created_epoch >= ?
            ORDER BY created_epoch DESC LIMIT 1
            """,
            (caller["id"], payload.recipientId, payload.mode, now_epoch - 20),
        ).fetchone()

        if recent:
            call_id = recent["id"]
            room_name = recent["room_name"]
        else:
            call_id = f"c_{uuid.uuid4().hex[:12]}"
            room_name = f"call-{call_id}"
            goal_text = (payload.goalText or payload.aiInstructions or "").strip()
            conn.execute(
                """
                INSERT INTO calls (
                    id, room_name, caller_id, recipient_id, mode, status,
                    language, purpose, goal_text, constraints_json, tone,
                    opening_message, additional_context, started_at,
                    created_epoch, updated_epoch
                )
                VALUES (?, ?, ?, ?, ?, 'ringing', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    call_id,
                    room_name,
                    caller["id"],
                    payload.recipientId,
                    payload.mode,
                    payload.language.strip() or "en-IN",
                    payload.purpose.strip() if payload.purpose else None,
                    goal_text,
                    json.dumps(constraints, ensure_ascii=False),
                    payload.tone.strip() if payload.tone else None,
                    payload.openingMessage.strip() if payload.openingMessage else None,
                    payload.additionalContext.strip() if payload.additionalContext else None,
                    now_iso,
                    now_epoch,
                    now_epoch,
                ),
            )
            conn.commit()

        call_row = _fetch_call_joined(conn, call_id)

    caller_identity = participant_identity(caller["id"], mode=payload.mode, role="caller")
    token = mint_access_token(
        room_name=room_name,
        identity=caller_identity,
        display_name=caller["displayName"] or caller["phoneNumber"],
    )

    dispatched = bool(call_row["agent_dispatched"])
    dispatch_id = call_row["agent_dispatch_id"]
    if payload.mode == "ai_assisted" and payload.dispatchImmediately:
        dispatched, dispatch_id = await _ensure_agent_dispatched(call_row)

    return {
        "callId": call_id,
        "roomName": room_name,
        "livekitUrl": livekit_url(),
        "token": token,
        "participantIdentity": caller_identity,
        "agentName": livekit_agent_name() if payload.mode == "ai_assisted" else None,
        "agentDispatched": dispatched,
        "agentDispatchId": dispatch_id,
        "status": call_row["status"],
    }


@app.post("/calls/{call_id}/accept")
async def accept_call(call_id: str, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    if not livekit_configured():
        raise HTTPException(status_code=503, detail="LiveKit is not configured on the backend.")

    with db_conn() as conn:
        row = _fetch_call_joined(conn, call_id)
        if not row:
            raise HTTPException(status_code=404, detail="Call not found.")
        if row["recipient_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Only the recipient can accept this call.")
        if row['status'] not in ('ringing', 'active') or (row['status'] == 'ringing' and int(time.time()) - row['created_epoch'] > 90):
            raise HTTPException(status_code=409, detail=f"Call is already {row['status']}.")

        now_epoch = int(time.time())
        now_iso = utc_now_iso()
        if row["status"] == "ringing":
            conn.execute(
                "UPDATE calls SET status = 'active', accepted_at = ?, updated_epoch = ? WHERE id = ?",
                (now_iso, now_epoch, call_id),
            )
            conn.commit()
        row = _fetch_call_joined(conn, call_id)

    try:
        dispatched, dispatch_id = await _ensure_agent_dispatched(row)
    except HTTPException:
        with db_conn() as conn:
            conn.execute(
                "UPDATE calls SET status = 'ringing', accepted_at = NULL WHERE id = ? AND status = 'active' AND agent_dispatched = 0",
                (call_id,),
            )
            conn.commit()
        raise
    with db_conn() as conn:
        current = _fetch_call_joined(conn, call_id)
    if current["status"] != "active":
        await delete_room_safely(row["room_name"])
        raise HTTPException(status_code=409, detail="Call ended during acceptance.")
    recipient_identity = participant_identity(user["id"], mode=row["mode"], role="recipient")
    token = mint_access_token(
        room_name=row["room_name"],
        identity=recipient_identity,
        display_name=user["displayName"] or user["phoneNumber"],
    )

    return {
        "callId": call_id,
        "roomName": row["room_name"],
        "livekitUrl": livekit_url(),
        "token": token,
        "participantIdentity": recipient_identity,
        "mode": row["mode"],
        "status": "active",
        "agentDispatched": dispatched,
        "agentDispatchId": dispatch_id,
        "assistedDisclosure": (
            "Assisted call — live transcription and user-approved synthesized voice are active."
            if row["mode"] == "ai_assisted"
            else None
        ),
    }


@app.post("/calls/{call_id}/reject")
async def reject_call(call_id: str, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        row = _fetch_call_joined(conn, call_id)
        if not row:
            raise HTTPException(status_code=404, detail="Call not found.")
        if row["recipient_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Only the recipient can reject this call.")
        if row["status"] != "ringing":
            raise HTTPException(status_code=409, detail="Call is no longer ringing.")
        conn.execute(
            "UPDATE calls SET status = 'declined', ended_at = ?, updated_epoch = ? WHERE id = ?",
            (utc_now_iso(), int(time.time()), call_id),
        )
        conn.commit()
    await delete_room_safely(row["room_name"])
    return {"ok": True, "callId": call_id, "status": "declined"}


@app.post("/calls/{call_id}/cancel")
async def cancel_call(call_id: str, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        row = _fetch_call_joined(conn, call_id)
        if not row:
            raise HTTPException(status_code=404, detail="Call not found.")
        if row["caller_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Only the caller can cancel this call.")
        if row["status"] != "ringing":
            raise HTTPException(status_code=409, detail="Call is no longer ringing.")
        conn.execute(
            "UPDATE calls SET status = 'cancelled', ended_at = ?, updated_epoch = ? WHERE id = ?",
            (utc_now_iso(), int(time.time()), call_id),
        )
        conn.commit()
    await delete_room_safely(row["room_name"])
    return {"ok": True, "callId": call_id, "status": "cancelled"}


@app.post("/calls/{call_id}/end")
async def end_call(call_id: str, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        row = _fetch_call_joined(conn, call_id)
        if not row:
            raise HTTPException(status_code=404, detail="Call not found.")
        if user["id"] not in (row["caller_id"], row["recipient_id"]):
            raise HTTPException(status_code=403, detail="Not a participant in this call.")

        now_epoch = int(time.time())
        duration = max(0, now_epoch - int(row["created_epoch"])) if row["status"] == "active" else row["duration_seconds"]
        final_status = {"active": "completed", "ringing": "cancelled"}.get(row["status"], row["status"])
        conn.execute(
            """
            UPDATE calls
            SET status = ?, ended_at = COALESCE(ended_at, ?),
                duration_seconds = COALESCE(duration_seconds, ?),
                updated_epoch = ?
            WHERE id = ?
            """,
            (final_status, utc_now_iso(), duration, now_epoch, call_id),
        )
        conn.commit()
    await delete_room_safely(row["room_name"])
    return {"ok": True, "callId": call_id, "status": final_status, "durationSeconds": duration}


@app.get("/calls/{call_id}")
def get_call_detail(call_id: str, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        row = _fetch_call_joined(conn, call_id)
    if not row:
        raise HTTPException(status_code=404, detail="Call not found.")
    if user["id"] not in (row["caller_id"], row["recipient_id"]):
        raise HTTPException(status_code=403, detail="Not a participant in this call.")
    return _serialize_call(row, user["id"])


# ---------------------------------------------------------------------------
# Post-Call Summary Callback (Agent -> Backend) & Authorized Retrieval
# ---------------------------------------------------------------------------


@app.post("/api/internal/calls/{call_id}/summary")
def persist_call_summary(
    call_id: str,
    payload: CallSummaryCallbackPayload,
    x_agent_secret: str | None = Header(default=None),
):
    _verify_agent_secret(x_agent_secret)
    if payload.call_id and payload.call_id != call_id:
        raise HTTPException(status_code=422, detail="Mismatched summary call.")

    with db_conn() as conn:
        call_row = conn.execute("SELECT id, caller_id FROM calls WHERE id = ?", (call_id,)).fetchone()
        if not call_row:
            raise HTTPException(status_code=404, detail="Call not found.")

        caller_settings = _get_or_create_settings(conn, call_row["caller_id"])
        # Respect user's privacy setting — never store if they turned transcripts/summaries off
        if not bool(caller_settings["save_call_transcripts"]):
            return {"ok": True, "callId": call_id, "stored": False, "reason": "disabled_by_user_privacy"}

        now_iso = payload.generated_at or utc_now_iso()
        raw_json = json.dumps(payload.model_dump(mode="json"), ensure_ascii=False)
        conn.execute(
            """
            INSERT INTO call_summaries (
                call_id, goal, goal_status, confirmed_details_json,
                tentative_offers_json, rejected_offers_json, disputed_items_json,
                unresolved_items_json, next_steps_json, raw_summary_json, received_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(call_id) DO UPDATE SET
                goal = excluded.goal,
                goal_status = excluded.goal_status,
                confirmed_details_json = excluded.confirmed_details_json,
                tentative_offers_json = excluded.tentative_offers_json,
                rejected_offers_json = excluded.rejected_offers_json,
                disputed_items_json = excluded.disputed_items_json,
                unresolved_items_json = excluded.unresolved_items_json,
                next_steps_json = excluded.next_steps_json,
                raw_summary_json = excluded.raw_summary_json,
                received_at = excluded.received_at
            """,
            (
                call_id,
                payload.goal,
                payload.goal_status,
                json.dumps(payload.confirmed_details, ensure_ascii=False),
                json.dumps(payload.tentative_offers, ensure_ascii=False),
                json.dumps(payload.rejected_offers, ensure_ascii=False),
                json.dumps(payload.disputed_items, ensure_ascii=False),
                json.dumps(payload.unresolved_items, ensure_ascii=False),
                json.dumps(payload.next_steps, ensure_ascii=False),
                raw_json,
                now_iso,
            ),
        )
        conn.commit()
    return {"ok": True, "callId": call_id, "stored": True}


@app.get("/calls/{call_id}/summary")
def get_call_summary(call_id: str, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with db_conn() as conn:
        call_row = conn.execute(
            "SELECT id, caller_id, recipient_id, mode FROM calls WHERE id = ?", (call_id,)
        ).fetchone()
        if not call_row:
            raise HTTPException(status_code=404, detail="Call not found.")
        if user["id"] not in (call_row["caller_id"], call_row["recipient_id"]):
            raise HTTPException(status_code=403, detail="Not authorized to view this call summary.")
        # Zero-leak privacy: detailed AI-assisted summary (with disputes/constraints) belongs ONLY to assisted user (caller)
        if call_row["mode"] == "ai_assisted" and user["id"] != call_row["caller_id"]:
            raise HTTPException(
                status_code=403,
                detail="Private AI call summaries are accessible only to the assisted user.",
            )
        row = conn.execute("SELECT * FROM call_summaries WHERE call_id = ?", (call_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Summary not yet available for this call.")

    return {
        "callId": row["call_id"],
        "goal": row["goal"],
        "goalStatus": row["goal_status"],
        "confirmedDetails": json.loads(row["confirmed_details_json"]),
        "tentativeOffers": json.loads(row["tentative_offers_json"]),
        "rejectedOffers": json.loads(row["rejected_offers_json"]),
        "disputedItems": json.loads(row["disputed_items_json"]),
        "unresolvedItems": json.loads(row["unresolved_items_json"]),
        "nextSteps": json.loads(row["next_steps_json"]),
        "receivedAt": row["received_at"],
    }
