"""Server-side LiveKit token minting, explicit agent dispatch, and room cleanup.

Keeps LIVEKIT_API_KEY and LIVEKIT_API_SECRET strictly on the backend and
guarantees unambiguous participant identities (`assisted:<id>` / `regular:<id>`)
compatible with the deployed `conversely-agent`.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

logger = logging.getLogger("conversely_api.livekit")

_TIME_HHMM_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def livekit_url() -> str:
    return os.getenv("LIVEKIT_URL", "").strip()


def livekit_api_key() -> str:
    return os.getenv("LIVEKIT_API_KEY", "").strip()


def livekit_api_secret() -> str:
    return os.getenv("LIVEKIT_API_SECRET", "").strip()


def livekit_agent_name() -> str:
    return os.getenv("LIVEKIT_AGENT_NAME", "conversely-agent").strip() or "conversely-agent"


def livekit_configured() -> bool:
    return bool(livekit_url() and livekit_api_key() and livekit_api_secret())


def participant_identity(user_id: str, *, mode: str, role: str) -> str:
    """Return canonical participant identity matching docs/events-contract.md."""
    if mode == "ai_assisted":
        prefix = "assisted" if role == "caller" else "regular"
        return f"{prefix}:{user_id}"
    return f"user:{user_id}"


def normalize_time_value(value: str | None) -> str | None:
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    if _TIME_HHMM_RE.match(raw):
        h, m = raw.split(":")
        return f"{int(h):02d}:{int(m):02d}"
    return raw


def normalize_constraints(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize optional pre-call constraints while preserving 0 and False values."""
    if not isinstance(raw, dict):
        return {}

    out: dict[str, Any] = {}

    if raw.get("preferredDay") is not None or raw.get("preferred_day") is not None:
        val = raw.get("preferred_day") if raw.get("preferred_day") is not None else raw.get("preferredDay")
        if isinstance(val, str) and val.strip():
            out["preferred_day"] = val.strip()

    alt_days = raw.get("alternative_days") if raw.get("alternative_days") is not None else raw.get("alternativeDays")
    if isinstance(alt_days, list):
        cleaned_days = [str(d).strip() for d in alt_days if str(d).strip()]
        if cleaned_days:
            out["alternative_days"] = cleaned_days

    unavail_days = raw.get("unavailable_days") if raw.get("unavailable_days") is not None else raw.get("unavailableDays")
    if isinstance(unavail_days, list):
        cleaned_unavail = [str(d).strip() for d in unavail_days if str(d).strip()]
        if cleaned_unavail:
            out["unavailable_days"] = cleaned_unavail

    after = raw.get("available_after") if raw.get("available_after") is not None else raw.get("availableAfter")
    if isinstance(after, str) and after.strip():
        out["available_after"] = normalize_time_value(after)

    before = raw.get("available_before") if raw.get("available_before") is not None else raw.get("availableBefore")
    if isinstance(before, str) and before.strip():
        out["available_before"] = normalize_time_value(before)

    # Preserve meaningful 0 budget!
    budget = raw.get("max_budget") if "max_budget" in raw else raw.get("maxBudget")
    if budget is not None and budget != "":
        out["max_budget"] = float(budget)

    currency = raw.get("currency")
    if isinstance(currency, str) and currency.strip():
        out["currency"] = currency.strip().upper()
    elif "max_budget" in out:
        out["currency"] = "INR"

    # Preserve meaningful False for advance_payment_allowed!
    for name in ("advance_payment_allowed", "advancePaymentAllowed"):
        if raw.get(name) is not None and not isinstance(raw[name], bool):
            raise ValueError("Expected a boolean for advance payment")
    if "advance_payment_allowed" in raw and raw["advance_payment_allowed"] is not None:
        out["advance_payment_allowed"] = bool(raw["advance_payment_allowed"])
    elif "advancePaymentAllowed" in raw and raw["advancePaymentAllowed"] is not None:
        out["advance_payment_allowed"] = bool(raw["advancePaymentAllowed"])

    blocked = raw.get("blocked_slots") if raw.get("blocked_slots") is not None else raw.get("blockedSlots")
    if isinstance(blocked, list):
        out["blocked_slots"] = [str(s).strip() for s in blocked if str(s).strip()]

    rules = raw.get("custom_rules") if raw.get("custom_rules") is not None else raw.get("customRules")
    if isinstance(rules, list):
        out["custom_rules"] = [str(s).strip() for s in rules if str(s).strip()]

    notes = raw.get("private_notes") if raw.get("private_notes") is not None else raw.get("privateNotes")
    if isinstance(notes, list):
        out["private_notes"] = [str(s).strip() for s in notes if str(s).strip()]

    return out


def build_dispatch_metadata(
    *,
    call_id: str,
    assisted_user_identity: str,
    regular_user_identity: str,
    language: str,
    goal_text: str,
    constraints: dict[str, Any],
    purpose: str | None = None,
    tone: str | None = None,
    opening_message: str | None = None,
    additional_context: str | None = None,
) -> str:
    """Build JSON string matching CallDispatchMetadata in conversely-agent."""
    payload: dict[str, Any] = {
        "call_id": call_id,
        "assisted_user_identity": assisted_user_identity,
        "regular_user_identity": regular_user_identity,
        "language": language or "en-IN",
        "goal_text": goal_text or "",
        "constraints": constraints or {},
    }
    if purpose:
        payload["purpose"] = purpose
    if tone:
        payload["tone"] = tone
    if opening_message:
        # Never auto-spoken; provided strictly as optional context for user-approved suggestion
        payload["opening_message"] = opening_message
    if additional_context:
        payload["additional_context"] = additional_context
    return json.dumps(payload, ensure_ascii=False)


def mint_access_token(*, room_name: str, identity: str, display_name: str) -> str:
    """Generate a server-signed LiveKit room JWT token."""
    from livekit import api

    return (
        api.AccessToken(livekit_api_key(), livekit_api_secret())
        .with_identity(identity)
        .with_name(display_name)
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


async def dispatch_agent(*, room_name: str, metadata_json: str) -> str:
    """Explicitly dispatch `conversely-agent` to `room_name`. Returns dispatch ID."""
    from livekit import api

    lk = api.LiveKitAPI(
        url=livekit_url(),
        api_key=livekit_api_key(),
        api_secret=livekit_api_secret(),
    )
    try:
        dispatch = await lk.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(
                agent_name=livekit_agent_name(),
                room=room_name,
                metadata=metadata_json,
            )
        )
        return str(dispatch.id)
    finally:
        await lk.aclose()


async def delete_room_safely(room_name: str) -> None:
    """Best-effort room cleanup; never raises if LiveKit room already closed."""
    if not livekit_configured():
        return
    try:
        from livekit import api

        lk = api.LiveKitAPI(
            url=livekit_url(),
            api_key=livekit_api_key(),
            api_secret=livekit_api_secret(),
        )
        try:
            await lk.room.delete_room(api.DeleteRoomRequest(room=room_name))
        finally:
            await lk.aclose()
    except Exception as exc:
        logger.debug("Room cleanup skipped for %s: %s", room_name, type(exc).__name__)
