"""Conversely AI LiveKit AgentServer entrypoint.

Run locally for dev:
    uv run python -m conversely_agent.main dev

Run for production / LiveKit Cloud:
    uv run python -m conversely_agent.main start
"""

from __future__ import annotations

import logging

from livekit import agents

from conversely_agent.config import get_settings
from conversely_agent.logging_utils import configure_logging
from conversely_agent.services.livekit_service import (
    ConverselyCallSession,
    parse_dispatch_metadata,
)
from conversely_agent.usage_tracker import UsageTracker

settings = get_settings()
configure_logging(settings.log_level, settings.secret_values())
logger = logging.getLogger("conversely_agent.main")

server = agents.AgentServer()


@server.rtc_session(agent_name=settings.livekit_agent_name)
async def entrypoint(ctx: agents.JobContext) -> None:
    """Explicit-dispatch entrypoint for one isolated Conversely AI voice call."""
    # Parse metadata strictly BEFORE joining audio subscriptions
    try:
        metadata = parse_dispatch_metadata(ctx.job.metadata)
    except Exception as exc:
        logger.error("Rejecting dispatch job %s due to invalid metadata: %s", ctx.job.id, exc)
        return

    # SUBSCRIBE_NONE guarantees we only ever subscribe to regular_user's audio track
    await ctx.connect(auto_subscribe=agents.AutoSubscribe.SUBSCRIBE_NONE)
    logger.info(
        "Connected to room '%s' for call_id=%s (agent_name=%s)",
        ctx.room.name,
        metadata.call_id,
        settings.livekit_agent_name,
    )

    tracker = UsageTracker(settings.resolved_usage_tracker_path)
    session = ConverselyCallSession(
        room=ctx.room,
        metadata=metadata,
        settings=settings,
        usage_tracker=tracker,
    )
    await session.run()


def main() -> None:
    agents.cli.run_app(server)


if __name__ == "__main__":
    main()
