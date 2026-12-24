import hashlib
import hmac
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from db import get_connection, init_db

load_dotenv()

APP_SECRET = os.getenv("APP_SECRET", "dev-only-secret-change-in-prod")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "").strip()
TWILIO_VERIFY_SERVICE_SID = os.getenv("TWILIO_VERIFY_SERVICE_SID", "").strip()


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
    init_db()
    yield


app = FastAPI(title="Conversely API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class OtpRequestPayload(BaseModel):
    phoneNumber: str


class OtpVerifyPayload(BaseModel):
    phoneNumber: str
    code: str
    challengeId: Optional[str] = None


class UpdateProfilePayload(BaseModel):
    displayName: Optional[str] = None
    bio: Optional[str] = None


def get_current_user(authorization: Optional[str]) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization token.")
    token = authorization.removeprefix("Bearer ").strip()
    with get_connection() as conn:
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
    return {
        "id": row["id"],
        "phoneNumber": row["phone_number"],
        "displayName": row["display_name"],
        "bio": row["bio"],
        "avatarUrl": row["avatar_url"],
        "isRegistered": True,
        "createdAt": row["created_at"],
    }


@app.get("/health")
def health():
    return {"ok": True, "smsConfigured": sms_configured()}


@app.post("/auth/otp/request")
async def request_otp(payload: OtpRequestPayload):
    phone = payload.phoneNumber.strip()
    if len("".join(ch for ch in phone if ch.isdigit())) < 7:
        raise HTTPException(status_code=400, detail="Invalid mobile number.")

    if not sms_configured():
        raise HTTPException(
            status_code=503,
            detail="SMS provider is not configured on the backend. Add TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM_NUMBER (or TWILIO_VERIFY_SERVICE_SID) to backend/.env.",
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
                    "Body": "sms_2fa",
                },
                auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
            )
        if resp.status_code >= 400:
            err_msg = resp.json().get("message", "Failed to send SMS verification code.")
            raise HTTPException(status_code=502, detail=err_msg)
        code_hash = hash_code(otp_code)

    with get_connection() as conn:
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
        raise HTTPException(
            status_code=503,
            detail="SMS provider is not configured on the backend.",
        )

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
        with get_connection() as conn:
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
            conn.execute("UPDATE otp_challenges SET verified = 1 WHERE id = ?", (row["id"],))
            conn.commit()

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    access_token = secrets.token_urlsafe(32)

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id, phone_number, display_name, bio, avatar_url, created_at FROM users WHERE phone_number = ?",
            (phone,),
        ).fetchone()

        if existing:
            user_id = existing["id"]
            user = {
                "id": existing["id"],
                "phoneNumber": existing["phone_number"],
                "displayName": existing["display_name"],
                "bio": existing["bio"],
                "avatarUrl": existing["avatar_url"],
                "isRegistered": True,
                "createdAt": existing["created_at"],
            }
        else:
            user_id = str(uuid.uuid4())
            conn.execute(
                "INSERT INTO users (id, phone_number, display_name, bio, avatar_url, created_at) VALUES (?, ?, NULL, NULL, NULL, ?)",
                (user_id, phone, now_iso),
            )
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
def logout(authorization: Optional[str] = Header(default=None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        with get_connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
    return {"success": True}


@app.patch("/users/me")
def update_me(payload: UpdateProfilePayload, authorization: Optional[str] = Header(default=None)):
    user = get_current_user(authorization)
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET display_name = COALESCE(?, display_name), bio = COALESCE(?, bio) WHERE id = ?",
            (payload.displayName, payload.bio, user["id"]),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, phone_number, display_name, bio, avatar_url, created_at FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()

    return {
        "id": row["id"],
        "phoneNumber": row["phone_number"],
        "displayName": row["display_name"],
        "bio": row["bio"],
        "avatarUrl": row["avatar_url"],
        "isRegistered": True,
        "createdAt": row["created_at"],
    }
