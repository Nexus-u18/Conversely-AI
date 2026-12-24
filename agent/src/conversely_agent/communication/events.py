"""Fail-closed LiveKit event publisher.

Private events ALWAYS require an explicit `destination_identities=[assisted_user_identity]`.
This module NEVER falls back to room-wide broadcasts for private payloads.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

from conversely_agent.communication.schemas import (
    PRIVATE_EVENTS_TOPIC,
    PUBLIC_STATUS_TOPIC,
    PrivateEventBase,
    SpeakingStatusEvent,
)

logger = logging.getLogger(__name__)


class DataPublisher(Protocol):
    async def publish_data(
        self,
        payload: bytes | str,
        *,
        reliable: bool = True,
        destination_identities: list[str] | None = None,
        topic: str = "",
    ) -> None: ...


class PrivateEventError(RuntimeError):
    """Raised when a private event cannot be safely targeted."""


class EventEmitter:
    """Routes private intelligence events strictly to the assisted user."""

    def __init__(
        self,
        publisher: DataPublisher,
        *,
        assisted_user_identity: str,
        regular_user_identity: str,
    ) -> None:
        if not assisted_user_identity or not assisted_user_identity.strip():
            raise ValueError("assisted_user_identity must be non-empty")
        if assisted_user_identity == regular_user_identity:
            raise ValueError("assisted_user_identity and regular_user_identity must be distinct")
        self._publisher = publisher
        self._assisted_id = assisted_user_identity.strip()
        self._regular_id = regular_user_identity.strip()
        self.sent_private_count = 0
        self.sent_public_count = 0

    @property
    def assisted_user_identity(self) -> str:
        return self._assisted_id

    @property
    def regular_user_identity(self) -> str:
        return self._regular_id

    async def send_private(self, event: PrivateEventBase) -> None:
        """Send a private event strictly to the assisted user. Fail closed if invalid."""
        if not self._assisted_id:
            raise PrivateEventError("Refusing to send private event without target identity")
        if isinstance(event, SpeakingStatusEvent):
            raise PrivateEventError("Use send_public_status for public SpeakingStatusEvent")

        payload = event.model_dump_json().encode("utf-8")
        await self._publisher.publish_data(
            payload,
            reliable=True,
            destination_identities=[self._assisted_id],
            topic=PRIVATE_EVENTS_TOPIC,
        )
        self.sent_private_count += 1

    async def send_public_status(self, status_event: SpeakingStatusEvent) -> None:
        """Send ONLY public speaking status (never private goals/suggestions)."""
        allowed_fields = {"schema_version", "type", "status", "timestamp"}
        raw: dict[str, Any] = status_event.model_dump()
        unexpected = set(raw.keys()) - allowed_fields
        if unexpected:
            raise PrivateEventError(f"Refusing to broadcast unexpected fields: {sorted(unexpected)}")

        payload = status_event.model_dump_json().encode("utf-8")
        await self._publisher.publish_data(
            payload,
            reliable=True,
            destination_identities=[],
            topic=PUBLIC_STATUS_TOPIC,
        )
        self.sent_public_count += 1
