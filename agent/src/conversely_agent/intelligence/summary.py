"""Structured post-call summary generation for Conversely AI.

Strictly separates confirmed details from tentative offers, rejected offers,
disputed information, and unresolved items. Missing details stay absent/unresolved.
"""

from __future__ import annotations

from conversely_agent.communication.schemas import CallSummary
from conversely_agent.intelligence.memory import ConversationMemory
from conversely_agent.intelligence.tools import AgentToolkit


def build_call_summary(
    memory: ConversationMemory,
    *,
    toolkit: AgentToolkit | None = None,
) -> CallSummary:
    """Build an accurate, deterministic CallSummary from structured memory."""
    kit = toolkit or AgentToolkit()
    items, missing, overall = kit.evaluate_goal(memory).data.values()
    verification = kit.verify_outcome(memory).data

    unresolved: list[str] = list(missing)
    for disputed in memory.disputed_items:
        field_name = disputed.get("field", "detail")
        prev_val = disputed.get("previous_confirmed")
        new_val = disputed.get("new_value")
        unresolved.append(
            f"Disputed {field_name}: previously confirmed '{prev_val}', later mentioned '{new_val}'"
        )

    for key, st in memory.fields.items():
        if st.status == "conflict":
            unresolved.append(f"Unresolved conflict on {key}: {st.value}")
        elif st.status in ("cancelled", "accepted", "rejected", "unresolved"):
            unresolved.append(f"{key}: {st.status} ({st.value})")
        elif st.status == "proposed":
            unresolved.append(f"Unconfirmed proposal for {key}: {st.value}")

    # Deduplicate while preserving order
    unresolved = list(dict.fromkeys(unresolved))

    # Map live goal status -> summary status
    if memory.disputed_items or any(st.status == "disputed" for st in memory.fields.values()):
        goal_status = "unresolved"
    elif any(st.status == "conflict" for st in memory.fields.values()):
        goal_status = "incomplete" if not memory.confirmed_details else "unresolved"
    elif overall == "completed" and verification.get("verified"):
        goal_status = "completed"
    elif memory.confirmed_details:
        goal_status = "partially_completed"
    else:
        goal_status = "incomplete"

    next_steps: list[str] = []
    if memory.disputed_items:
        next_steps.append("Follow up to verify the disputed details before proceeding.")
    if any(st.status == "conflict" for st in memory.fields.values()):
        next_steps.append("Decide whether to adjust constraints or contact another option.")
    if goal_status == "completed":
        next_steps.append("Proceed with the confirmed details and save a reminder if needed.")
    elif not next_steps:
        next_steps.append("Follow up to confirm remaining unverified details.")

    return CallSummary(
        call_id=memory.call_id,
        goal=memory.goal_text or "Assistive conversation",
        goal_status=goal_status,
        confirmed_details=dict(memory.confirmed_details),
        tentative_offers=list(memory.tentative_offers),
        rejected_offers=list(memory.rejected_offers),
        disputed_items=list(memory.disputed_items),
        unresolved_items=unresolved,
        next_steps=next_steps,
    )
