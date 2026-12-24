"""Explicit agent tools for Conversely AI.

Provides genuine, deterministic internal tools plus a clearly labelled
TEST-FIXTURE calendar checker (never fabricates live external calendar state).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversely_agent.communication.schemas import ConflictInfo, UserConstraints
from conversely_agent.intelligence.constraints import (
    check_advance_payment,
    check_budget,
    check_time_availability,
    detect_contradiction,
    evaluate_all_constraints,
    extract_constraints_from_goal_text,
    normalize_day,
    parse_time_to_24h,
)
from conversely_agent.intelligence.memory import ConversationMemory


@dataclass
class ToolResult:
    tool: str
    ok: bool
    summary: str
    data: Any = None
    is_mock_fixture: bool = False


class MockCalendarFixture:
    """Clearly labelled TEST FIXTURE for calendar availability checks.

    Do NOT treat this as a real external calendar integration.
    """

    def __init__(self, busy_slots: list[str] | None = None) -> None:
        self._busy = list(busy_slots or ["Monday 17:00", "Wednesday 11:00"])

    def check_calendar_availability(self, day: str | None, time_str: str | None) -> ToolResult:
        target_day = normalize_day(day)
        target_hhmm = parse_time_to_24h(time_str)
        if not target_hhmm:
            return ToolResult(
                tool="check_calendar_availability",
                ok=True,
                summary="No specific time provided to check calendar.",
                data={"available": None, "source": "test_fixture"},
                is_mock_fixture=True,
            )
        for slot in self._busy:
            slot_day = normalize_day(slot)
            slot_hhmm = parse_time_to_24h(slot)
            if slot_hhmm == target_hhmm and (slot_day is None or target_day is None or slot_day == target_day):
                return ToolResult(
                    tool="check_calendar_availability",
                    ok=True,
                    summary=f"[Test fixture] Busy slot overlaps with {target_day or 'day'} {target_hhmm}.",
                    data={"available": False, "conflicting_slot": slot, "source": "test_fixture"},
                    is_mock_fixture=True,
                )
        return ToolResult(
            tool="check_calendar_availability",
            ok=True,
            summary=f"[Test fixture] Slot appears free on {target_day or 'day'} {target_hhmm}.",
            data={"available": True, "source": "test_fixture"},
            is_mock_fixture=True,
        )


class AgentToolkit:
    """Registry of callable tools used by the Conversely AI orchestrator."""

    def __init__(self, calendar: MockCalendarFixture | None = None) -> None:
        self.calendar = calendar

    def extract_constraints(self, goal_text: str) -> ToolResult:
        extracted = extract_constraints_from_goal_text(goal_text)
        return ToolResult(
            tool="extract_constraints",
            ok=True,
            summary="Parsed structured constraints from goal text.",
            data=extracted,
        )

    def check_budget_tool(
        self,
        proposed_price: float | None,
        constraints: UserConstraints,
    ) -> ToolResult:
        conflict = check_budget(proposed_price, constraints.max_budget, constraints.currency)
        if conflict:
            return ToolResult(
                tool="check_budget",
                ok=True,
                summary=conflict.reason or "Budget conflict detected.",
                data=conflict,
            )
        return ToolResult(
            tool="check_budget",
            ok=True,
            summary="Within budget." if proposed_price is not None else "No price mentioned yet.",
            data=None,
        )

    def check_time_tool(
        self,
        proposed_time: str | None,
        proposed_day: str | None,
        constraints: UserConstraints,
    ) -> ToolResult:
        conflicts = check_time_availability(proposed_time, proposed_day, constraints)
        if conflicts:
            return ToolResult(
                tool="check_time_availability",
                ok=True,
                summary=conflicts[0].reason or "Time conflict detected.",
                data=conflicts,
            )
        return ToolResult(
            tool="check_time_availability",
            ok=True,
            summary="Time fits user availability." if proposed_time else "No time mentioned yet.",
            data=[],
        )

    def check_advance_tool(
        self,
        facts: dict[str, Any],
        constraints: UserConstraints,
    ) -> ToolResult:
        conflict = check_advance_payment(
            facts.get("advance_payment_required"),
            facts.get("advance_amount"),
            constraints.advance_payment_allowed,
            constraints.currency,
        )
        return ToolResult(
            tool="check_advance_payment",
            ok=True,
            summary=conflict.reason if conflict else "No advance payment conflict.",
            data=conflict,
        )

    def detect_conflict(
        self,
        facts: dict[str, Any],
        memory: ConversationMemory,
    ) -> ToolResult:
        conflicts = evaluate_all_constraints(facts, memory.constraints, memory.confirmed_details)
        return ToolResult(
            tool="detect_conflict",
            ok=True,
            summary=(
                f"{len(conflicts)} conflict(s) detected."
                if conflicts
                else "No conflicts detected."
            ),
            data=conflicts,
        )

    def detect_contradiction_tool(
        self,
        facts: dict[str, Any],
        memory: ConversationMemory,
    ) -> ToolResult:
        contradictions = detect_contradiction(memory.confirmed_details, facts)
        return ToolResult(
            tool="detect_contradiction",
            ok=True,
            summary=(
                contradictions[0].reason or "Contradiction detected."
                if contradictions
                else "No contradictions."
            ),
            data=contradictions,
        )

    def update_conversation_state(
        self,
        memory: ConversationMemory,
        turn_id: str,
        facts: dict[str, Any],
        conflicts: list[ConflictInfo],
    ) -> ToolResult:
        memory.apply_extracted_facts(facts, conflicts, turn_id=turn_id)
        return ToolResult(
            tool="update_conversation_state",
            ok=True,
            summary="Updated isolated conversation memory.",
            data=memory.compact_state_summary(),
        )

    def evaluate_goal(self, memory: ConversationMemory) -> ToolResult:
        items, missing, overall = memory.build_goal_items()
        return ToolResult(
            tool="evaluate_goal",
            ok=True,
            summary=f"Goal status: {overall} ({len(missing)} missing item(s)).",
            data={"items": items, "missing": missing, "overall_status": overall},
        )

    def verify_outcome(self, memory: ConversationMemory) -> ToolResult:
        """Verify whether the call outcome is clean or has disputed/unresolved items."""
        issues: list[str] = []
        if memory.disputed_items:
            issues.append(f"{len(memory.disputed_items)} disputed detail(s) require clarification")
        for key, st in memory.fields.items():
            if st.status == "conflict":
                issues.append(f"Unresolved conflict on '{key}'")
            elif st.status == "proposed":
                issues.append(f"'{key}' was proposed but not confirmed")
        verified = not issues and bool(memory.confirmed_details)
        return ToolResult(
            tool="verify_outcome",
            ok=True,
            summary="Outcome verified." if verified else "Outcome has unverified items.",
            data={"verified": verified, "issues": issues},
        )
