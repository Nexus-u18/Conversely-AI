"""Optional FastAPI backend callback client for durable summary handoff."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import httpx

from conversely_agent.communication.schemas import CallSummary

if TYPE_CHECKING:
    from conversely_agent.config import Settings

logger = logging.getLogger(__name__)


async def post_call_summary(settings: Settings, summary: CallSummary) -> bool:
    """POST final summary to FastAPI internal endpoint if configured.

    Protects against lost summaries if the assisted user disconnects before
    the LiveKit room closes. Never raises into room teardown.
    """
    base = settings.backend_base_url.strip().rstrip("/")
    secret = settings.agent_shared_secret.get_secret_value().strip()
    if not base or not secret:
        return False

    url = f"{base}/api/internal/calls/{summary.call_id}/summary"
    headers = {
        "Content-Type": "application/json",
        "X-Agent-Secret": secret,
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, json=summary.model_dump(mode="json"), headers=headers)
            if 200 <= resp.status_code < 300:
                logger.info("Persisted summary for call_id=%s to backend (HTTP %d)", summary.call_id, resp.status_code)
                return True
            logger.warning(
                "Backend summary callback returned HTTP %d for call_id=%s",
                resp.status_code,
                summary.call_id,
            )
            return False
    except Exception as exc:
        logger.warning("Failed to POST summary for call_id=%s: %s", summary.call_id, type(exc).__name__)
        return False
