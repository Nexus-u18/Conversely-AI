"""Isolated per-room structured conversation memory.

Strictly distinguishes:
- Proposed (caller offered something)
- Requested (user asked for something)
- Accepted (user explicitly approved a reply accepting it)
- Confirmed (caller confirmed the detail)
- Disputed (contradiction reopened a confirmed field — never silently overwritten!)
- Rejected (user/caller rejected an offer)
- Unresolved (still ambiguous or unconfirmed)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from conversely_agent.communication.schemas import (
    ConflictInfo,
    FieldStatus,
    GoalRequirementItem,
    SuggestedReply,
    UserConstraints,
)
from conversely_agent.intelligence.constraints import format_hhmm_friendly


@dataclass
class TurnRecord:
    turn_id: str
    speaker: str  # "regular_user" | "assisted_user"
    text: str
    extracted_facts: dict[str, Any] = field(default_factory=dict)


@dataclass
class FieldState:
    value: Any = None
    status: FieldStatus = "pending"
    previous_confirmed_value: Any = None
    detail: str | None = None


class ConversationMemory:
    """Bounded, room-isolated structured state for one active Conversely AI call."""

    MAX_HISTORY_TURNS = 10

    def __init__(
        self,
        *,
        call_id: str,
        goal_text: str = "",
        language: str = "en-IN",
        constraints: UserConstraints | None = None,
        purpose: str | None = None,
        tone: str | None = None,
        opening_message: str | None = None,
        additional_context: str | None = None,
    ) -> None:
        self.call_id = call_id
        self.goal_text = goal_text.strip()
        self.language = language or "en-IN"
        self.constraints = constraints or UserConstraints()
        self.purpose = (purpose or "").strip() or None
        self.tone = (tone or "").strip() or None
        self.opening_message = (opening_message or "").strip() or None
        self.additional_context = (additional_context or "").strip() or None

        self.turns: list[TurnRecord] = []
        self.turn_counter = 0
        self.config_revision = 0

        # Active suggestion cache per turn_id so RPC selected_reply resolves exact text
        self.suggestions_by_turn: dict[str, dict[str, SuggestedReply]] = {}
        self.latest_turn_id: str | None = None

        # Structured field tracking
        self.fields: dict[str, FieldState] = {}
        self.confirmed_details: dict[str, Any] = {}
        self.tentative_offers: list[dict[str, Any]] = []
        self.rejected_offers: list[dict[str, Any]] = []
        self.disputed_items: list[dict[str, Any]] = []
        self.pending_questions: list[str] = []
        self.active_conflicts: list[ConflictInfo] = []
        self.extra_details: dict[str, Any] = {}  # e.g. doctor name, address, ref number

        # Request-ID deduplication set for RPC safety
        self.processed_request_ids: set[str] = set()

    def next_turn_id(self) -> str:
        self.turn_counter += 1
        return f"turn_{self.turn_counter:02d}"

    def register_request_id(self, request_id: str) -> bool:
        """Return True if request_id is new; False if it is a duplicate."""
        if request_id in self.processed_request_ids:
            return False
        self.processed_request_ids.add(request_id)
        return True

    def add_caller_turn(
        self,
        turn_id: str,
        text: str,
        extracted_facts: dict[str, Any] | None = None,
    ) -> None:
        self.turns.append(
            TurnRecord(
                turn_id=turn_id,
                speaker="regular_user",
                text=text,
                extracted_facts=dict(extracted_facts or {}),
            )
        )
        self.latest_turn_id = turn_id
        self.suggestions_by_turn.clear()

    def add_user_spoken_turn(self, turn_id: str, text: str) -> None:
        self.turns.append(TurnRecord(turn_id=turn_id, speaker="assisted_user", text=text))
        # Only an explicit response to the current offer can accept/reject it.
        if turn_id != self.latest_turn_id or "?" in text:
            return
        reject = re.search(r"^(?:no(?:[.,!]| thanks| thank you|$)|i (?:decline|can.t make)|that (?:time|day) doesn.t work|नहीं|nahi\b)", text, re.I)
        accept = re.search(r"^(?:yes[,. ]+please (?:book|confirm)|please (?:book|confirm) (?:it|that)|i accept\b|हाँ,? बुक)", text, re.I)
        if not (reject or accept):
            return
        offer = {k: s.value for k, s in self.fields.items() if s.status in ("proposed", "satisfied", "conflict")}
        blocked = self.active_conflicts or any(s.status in ("conflict", "disputed") for s in self.fields.values())
        if not offer or (accept and blocked):
            return
        if reject:
            self.rejected_offers.append({"turn_id": turn_id, **offer, "reason": "User declined"})
        for key in offer:
            self.fields[key].status = "rejected" if reject else "accepted"
            self.fields[key].detail = "User declined" if reject else "Awaiting caller confirmation"

    def store_suggestions(self, turn_id: str, replies: list[SuggestedReply]) -> None:
        self.suggestions_by_turn[turn_id] = {r.id: r for r in replies}
        self.latest_turn_id = turn_id

    def resolve_suggestion(self, turn_id: str, reply_id: str) -> SuggestedReply | None:
        return self.suggestions_by_turn.get(turn_id, {}).get(reply_id)

    def apply_extracted_facts(
        self,
        facts: dict[str, Any],
        conflicts: list[ConflictInfo],
        *,
        turn_id: str,
    ) -> None:
        """Merge caller-extracted facts into structured memory safely."""
        self.active_conflicts = list(conflicts)
        if facts.get("withdrawn") and self.confirmed_details:
            for key, state in self.fields.items():
                if key in self.confirmed_details:
                    state.status = "unresolved"
                    state.detail = "Caller withdrew confirmation"
            self.confirmed_details.clear()
            return
        if facts.get("cancelled"):
            self.confirmed_details.clear()
            self.disputed_items.clear()
            self.extra_details.clear()
            for state in self.fields.values():
                state.status = "cancelled"
                state.detail = "Caller reported cancellation"
            return
        contradiction_fields = {
            c.field for c in conflicts if c.kind == "contradiction" and c.field
        }
        constraint_conflict_fields = {
            c.field for c in conflicts if c.kind != "contradiction" and c.field
        }

        unavail_day = facts.get("unavailable_day") or (facts.get("day") if facts.get("slot_unavailable") else None)
        if facts.get("slot_unavailable") and unavail_day:
            self.rejected_offers.append(
                {
                    "turn_id": turn_id,
                    "day": unavail_day,
                    "time": None if facts.get("unavailable_day") else facts.get("time"),
                    "reason": "Caller reported unavailable / fully booked",
                }
            )
            # Reopen confirmed day if caller now says that confirmed day is unavailable
            confirmed_day = self.confirmed_details.get("day")
            if confirmed_day and str(confirmed_day).lower() == str(unavail_day).lower():
                self.fields["day"] = FieldState(
                    value=confirmed_day,
                    status="disputed",
                    previous_confirmed_value=confirmed_day,
                    detail=f"Caller later stated {unavail_day} is unavailable.",
                )
                self.disputed_items.append(
                    {
                        "turn_id": turn_id,
                        "field": "day",
                        "previous_confirmed": confirmed_day,
                        "new_value": f"{unavail_day} unavailable",
                        "status": "disputed",
                    }
                )
                self.confirmed_details.pop("day", None)

        if facts.get("advance_payment_required") is False:
            self.fields.pop("advance_amount", None)
            self.confirmed_details.pop("advance_amount", None)

        caller_confirmed = bool(facts.get("caller_confirmed"))

        for key in ("day", "time", "price", "advance_payment_required", "advance_amount"):
            if key not in facts or facts[key] is None:
                continue
            val = facts[key]
            # Do not treat an unavailable day as a proposed/confirmed alternative day
            if key == "day" and facts.get("slot_unavailable") and unavail_day and str(val).lower() == str(unavail_day).lower():
                continue
            existing = self.fields.get(key)

            # Never silently overwrite a confirmed value when a contradiction occurs
            if key in contradiction_fields and existing and key in self.confirmed_details:
                prev_val = existing.value
                self.fields[key] = FieldState(
                    value=prev_val,
                    status="disputed",
                    previous_confirmed_value=prev_val,
                    detail=f"Conflicting new value mentioned: {val}",
                )
                self.disputed_items.append(
                    {
                        "turn_id": turn_id,
                        "field": key,
                        "previous_confirmed": prev_val,
                        "new_value": val,
                        "status": "disputed",
                    }
                )
                # Keep out of confirmed_details until re-verified
                self.confirmed_details.pop(key, None)
                continue

            if key in constraint_conflict_fields or (key == "advance_payment_required" and "advance_payment" in constraint_conflict_fields):
                self.fields[key] = FieldState(
                    value=val,
                    status="conflict",
                    detail="Violates user constraint",
                )
                self.tentative_offers.append({"turn_id": turn_id, "field": key, "value": val, "status": "conflict"})
                continue

            if caller_confirmed and not facts.get("slot_unavailable"):
                self.disputed_items = [d for d in self.disputed_items if d.get("field") != key]
                self.fields[key] = FieldState(value=val, status="confirmed")
                self.confirmed_details[key] = val
            else:
                if existing and existing.status in ('confirmed', 'disputed'):
                    continue
                self.fields[key] = FieldState(
                    value=val, status="proposed", detail="Tentative" if facts.get("tentative") else None
                )
                offer = {"turn_id": turn_id, "field": key, "value": val, "status": "proposed"}
                if offer not in self.tentative_offers:
                    self.tentative_offers.append(offer)

        # Store descriptive non-conflicting metadata (e.g. doctor, clinic, ref_id)
        for extra_key in ("doctor", "location", "address", "reference_id", "service"):
            if facts.get(extra_key):
                self.extra_details[extra_key] = facts[extra_key]
                if caller_confirmed:
                    self.confirmed_details[extra_key] = facts[extra_key]

    def recent_turns_text(self) -> str:
        """Compact rolling window of recent turns for token-efficient LLM prompts."""
        window = self.turns[-self.MAX_HISTORY_TURNS :]
        if not window:
            return "(no previous turns)"
        lines: list[str] = []
        for t in window:
            role = "Caller" if t.speaker == "regular_user" else "User(spoken)"
            lines.append(f"[{t.turn_id}] {role}: {t.text}")
        return "\n".join(lines)

    def reevaluate_constraints(self, conflicts: list[ConflictInfo]) -> None:
        """Re-evaluate existing tracked fields after user updates constraints mid-call."""
        self.active_conflicts = list(conflicts)
        conflict_fields = {
            c.field for c in conflicts if c.kind != "contradiction" and c.field
        }
        for key, st in list(self.fields.items()):
            if st.status in ("cancelled", "rejected", "disputed"):
                continue
            has_conflict = key in conflict_fields or (
                key == "advance_payment_required" and "advance_payment" in conflict_fields
            )
            if has_conflict:
                st.status = "conflict"
                st.detail = "Violates updated user constraint"
            elif st.status == "conflict" and key in self.confirmed_details:
                st.status = "confirmed"
                st.detail = None
            elif st.status == "conflict":
                # Constraint was relaxed by the user — clear stale conflict immediately!
                if key == "price" and self.constraints.max_budget is not None and isinstance(st.value, (int, float)) and st.value <= self.constraints.max_budget:
                    st.status = "satisfied"
                else:
                    st.status = "proposed"
                st.detail = "Cleared after updated preference"

    def compact_state_summary(self) -> dict[str, Any]:
        """Minimal JSON snapshot of structured memory for LLM context."""
        summary: dict[str, Any] = {
            "goal": self.goal_text,
            "constraints": self.constraints.model_dump(exclude_none=True, exclude={"private_notes"}),
            "confirmed": self.confirmed_details,
            "fields": {
                k: {"value": v.value, "status": v.status}
                for k, v in self.fields.items()
            },
            "disputed_items": [
                {
                    "field": d.get("field"),
                    "previous": d.get("previous_confirmed"),
                    "new": d.get("new_value"),
                }
                for d in self.disputed_items[-5:]
            ],
            "rejected_offers": [
                {
                    "day": r.get("day"),
                    "time": r.get("time"),
                }
                for r in self.rejected_offers[-8:]
            ],
            "extras": self.extra_details,
        }
        if self.purpose:
            summary["purpose"] = self.purpose
        if self.tone:
            summary["tone"] = self.tone
        if self.additional_context:
            summary["additional_context"] = self.additional_context
        return summary

    def build_goal_items(self) -> tuple[list[GoalRequirementItem], list[str], str]:
        """Build live goal tracking rows, missing info list, and overall status."""
        items: list[GoalRequirementItem] = []
        missing: list[str] = []

        if self.constraints.preferred_day or self.constraints.alternative_days or "day" in self.fields:
            f = self.fields.get("day")
            if f:
                items.append(GoalRequirementItem(key="day", label="Preferred day", status=f.status, value=f.value, detail=f.detail))
            else:
                items.append(GoalRequirementItem(key="day", label="Preferred day", status="pending"))
                missing.append("Confirmed day")

        if self.constraints.available_after or self.constraints.available_before or "time" in self.fields:
            f = self.fields.get("time")
            if f:
                items.append(
                    GoalRequirementItem(
                        key="time",
                        label="Preferred time",
                        status=f.status,
                        value=format_hhmm_friendly(str(f.value)) if f.value else None,
                        detail=f.detail,
                    )
                )
            else:
                items.append(GoalRequirementItem(key="time", label="Preferred time", status="pending"))
                missing.append("Confirmed time")

        if self.constraints.max_budget is not None or "price" in self.fields:
            f = self.fields.get("price")
            if f:
                status = f.status
                if (
                    status == "proposed"
                    and self.constraints.max_budget is not None
                    and isinstance(f.value, (int, float))
                    and f.value <= self.constraints.max_budget
                ):
                    status = "satisfied"
                items.append(GoalRequirementItem(key="price", label="Budget / fee", status=status, value=f.value, detail=f.detail))
            else:
                items.append(GoalRequirementItem(key="price", label="Budget / fee", status="pending"))
                missing.append("Fee / price")

        if self.constraints.advance_payment_allowed is False or "advance_payment_required" in self.fields:
            f = self.fields.get("advance_payment_required")
            if f:
                status = f.status
                if f.value is False and status in ("proposed", "confirmed"):
                    status = "satisfied" if status == "proposed" else "confirmed"
                items.append(GoalRequirementItem(key="advance_payment", label="Advance payment rule", status=status, value=f.value, detail=f.detail))
            else:
                items.append(GoalRequirementItem(key="advance_payment", label="Advance payment rule", status="pending"))
                missing.append("Advance payment policy")

        # Overall status
        statuses = {item.status for item in items}
        if statuses.intersection({"disputed", "unresolved", "cancelled"}):
            overall = "unresolved"
        elif any(s == "conflict" for s in statuses):
            overall = "blocked"
        elif items and statuses == {"confirmed"}:
            overall = "completed"
        elif any(s in ("confirmed", "satisfied", "proposed") for s in statuses):
            overall = "partially_completed" if missing else "in_progress"
        else:
            overall = "in_progress"

        if not items:
            missing.append("Caller confirmation")

        return items, missing, overall
