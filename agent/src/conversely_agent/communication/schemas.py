"""Shared event and RPC schemas for Conversely AI.

Single source of truth for:
- Dispatch job metadata passed by FastAPI (`CallDispatchMetadata`)
- Private events sent ONLY to the assisted user (`conversely.events`)
- Public status sent to both participants (`conversely.status`)
- RPC payloads sent FROM the assisted user TO the agent
- Structured intelligence models (goal, constraints, memory, summary)
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

PRIVATE_EVENTS_TOPIC = "conversely.events"
PUBLIC_STATUS_TOPIC = "conversely.status"

RPC_SELECTED_REPLY = "selected_reply"
RPC_CUSTOM_REPLY = "custom_reply"
RPC_UPDATE_CALL_CONFIG = "update_call_config"
RPC_END_CALL = "end_call"

SCHEMA_VERSION = "1.0"

FieldStatus = Literal[
    "pending",
    "proposed",
    "accepted",
    "cancelled",
    "satisfied",
    "conflict",
    "rejected",
    "confirmed",
    "disputed",
    "unresolved",
]


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


# ---------------------------------------------------------------------------
# Pre-call goal & constraint configuration
# ---------------------------------------------------------------------------


class UserConstraints(BaseModel):
    preferred_day: str | None = None
    alternative_days: list[str] = Field(default_factory=list)
    unavailable_days: list[str] = Field(
        default_factory=list,
        description="Days the user cannot attend (e.g. ['Monday'])",
    )
    available_after: str | None = Field(default=None, description="24h HH:MM format, e.g. 16:00")
    available_before: str | None = Field(default=None, description="24h HH:MM format, e.g. 20:00")
    max_budget: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR")
    advance_payment_allowed: bool | None = None
    blocked_slots: list[str] = Field(
        default_factory=list,
        description="Optional busy slots (e.g. 'monday 17:00' or '17:00')",
    )
    custom_rules: list[str] = Field(default_factory=list)
    private_notes: list[str] = Field(
        default_factory=list,
        description="Never shared with regular user unless explicitly approved",
    )


class CallDispatchMetadata(BaseModel):
    """JSON payload passed via LiveKit explicit dispatch `ctx.job.metadata`."""

    call_id: str = Field(min_length=1)
    assisted_user_identity: str = Field(min_length=1)
    regular_user_identity: str = Field(min_length=1)
    language: str = Field(default="en-IN")
    goal_text: str = Field(default="")
    constraints: UserConstraints = Field(default_factory=UserConstraints)
    purpose: str | None = Field(default=None, max_length=120)
    tone: str | None = Field(default=None, max_length=60)
    opening_message: str | None = Field(
        default=None,
        max_length=500,
        description="Optional draft shown to the assisted user; NEVER auto-spoken.",
    )
    additional_context: str | None = Field(default=None, max_length=1000)


# ---------------------------------------------------------------------------
# Private events (Agent -> Assisted User ONLY)
# ---------------------------------------------------------------------------


class SuggestedReply(BaseModel):
    id: str
    text: str
    intent: str = "contextual"
    requires_confirmation: bool = False


class ConflictInfo(BaseModel):
    detected: bool = False
    kind: str | None = None
    field: str | None = None
    reason: str | None = None
    expected_value: Any = None
    proposed_value: Any = None
    difference: float | None = None
    severity: Literal["info", "warning", "critical"] = "info"


class GoalRequirementItem(BaseModel):
    key: str
    label: str
    status: FieldStatus
    value: Any = None
    detail: str | None = None


class PrivateEventBase(BaseModel):
    schema_version: str = SCHEMA_VERSION
    call_id: str
    timestamp: str = Field(default_factory=utc_now_iso)


class AgentReadyEvent(PrivateEventBase):
    type: Literal["agent_ready"] = "agent_ready"
    language: str
    goal_text: str
    llm_primary: str
    quick_replies: list[SuggestedReply]


class TranscriptEvent(PrivateEventBase):
    type: Literal["transcript"] = "transcript"
    turn_id: str
    speaker: Literal["regular_user"] = "regular_user"
    text: str
    is_final: bool
    language: str | None = None


class SuggestionsEvent(PrivateEventBase):
    type: Literal["suggestions"] = "suggestions"
    turn_id: str
    replies: list[SuggestedReply]
    conflict: ConflictInfo | None = None
    provider: str | None = None
    latency_ms: int | None = None
    degraded: bool = False


class ConstraintWarningEvent(PrivateEventBase):
    type: Literal["constraint_warning"] = "constraint_warning"
    turn_id: str
    warnings: list[ConflictInfo]


class GoalProgressEvent(PrivateEventBase):
    type: Literal["goal_progress"] = "goal_progress"
    goal: str
    overall_status: Literal["in_progress", "completed", "partially_completed", "blocked", "unresolved"]
    items: list[GoalRequirementItem]
    missing_information: list[str] = Field(default_factory=list)


class AgentActivityEvent(PrivateEventBase):
    type: Literal["agent_activity"] = "agent_activity"
    turn_id: str | None = None
    status: str
    tool: str | None = None


class CallSummary(BaseModel):
    call_id: str
    goal: str
    goal_status: Literal["completed", "partially_completed", "incomplete", "unresolved"]
    confirmed_details: dict[str, Any] = Field(default_factory=dict)
    tentative_offers: list[dict[str, Any]] = Field(default_factory=list)
    rejected_offers: list[dict[str, Any]] = Field(default_factory=list)
    disputed_items: list[dict[str, Any]] = Field(default_factory=list)
    unresolved_items: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    generated_at: str = Field(default_factory=utc_now_iso)


class CallSummaryEvent(PrivateEventBase):
    type: Literal["call_summary"] = "call_summary"
    summary: CallSummary


class AgentErrorEvent(PrivateEventBase):
    type: Literal["agent_error"] = "agent_error"
    code: str
    message: str
    recoverable: bool = True
    turn_id: str | None = None


# ---------------------------------------------------------------------------
# Public status event (Agent -> Both participants; NO private data allowed)
# ---------------------------------------------------------------------------


class SpeakingStatusEvent(BaseModel):
    schema_version: str = SCHEMA_VERSION
    type: Literal["speaking_status"] = "speaking_status"
    status: Literal["idle", "synthesizing", "speaking", "error"]
    timestamp: str = Field(default_factory=utc_now_iso)


# ---------------------------------------------------------------------------
# RPC payloads (Assisted User -> Agent)
# ---------------------------------------------------------------------------


class SelectedReplyRequest(BaseModel):
    request_id: str = Field(min_length=4, max_length=128)
    turn_id: str = Field(min_length=1, max_length=64)
    reply_id: str = Field(min_length=1, max_length=64)


class CustomReplyRequest(BaseModel):
    request_id: str = Field(min_length=4, max_length=128)
    text: str = Field(min_length=1, max_length=500)


class UpdateCallConfigRequest(BaseModel):
    request_id: str = Field(min_length=4, max_length=128)
    goal_text: str | None = Field(default=None, max_length=1000)
    constraints: UserConstraints | None = None
    language: str | None = Field(default=None, max_length=16)
    purpose: str | None = Field(default=None, max_length=120)
    tone: str | None = Field(default=None, max_length=60)
    opening_message: str | None = Field(default=None, max_length=500)
    additional_context: str | None = Field(default=None, max_length=1000)


class EndCallRequest(BaseModel):
    request_id: str = Field(min_length=4, max_length=128)


class RpcResponse(BaseModel):
    ok: bool
    status: Literal["accepted", "duplicate", "rejected", "unauthorized", "stale", "busy", "error"]
    request_id: str | None = None
    spoken_text: str | None = None
    reason: str | None = None
