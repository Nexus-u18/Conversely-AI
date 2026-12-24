"""Core conversation intelligence orchestrator for Conversely AI.

Coordinates:
1. Safety / OTP / prompt-injection assessment
2. Deterministic fact extraction (regex/parsers for time, day, budget, advance)
3. Optional LLM structured extraction & contextual reply generation (Groq -> Gemini)
4. Deterministic constraint & contradiction evaluation
5. Memory updates (never overwriting confirmed facts on contradiction)
6. Live goal progress evaluation
7. Verified post-call summary generation
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from conversely_agent.communication.schemas import (
    AgentActivityEvent,
    CallSummary,
    ConflictInfo,
    ConstraintWarningEvent,
    GoalProgressEvent,
    SuggestedReply,
    SuggestionsEvent,
    UserConstraints,
)
from conversely_agent.intelligence.constraints import (
    extract_constraints_from_goal_text,
    extract_deterministic_facts,
    has_tentative_hedging,
)
from conversely_agent.intelligence.memory import ConversationMemory
from conversely_agent.intelligence.phrases import quick_reply_lookup
from conversely_agent.intelligence.safety import (
    assess_caller_speech,
    sanitize_untrusted_text,
)
from conversely_agent.intelligence.suggestions import (
    COMPACT_SYSTEM_PROMPT,
    build_deterministic_fallback_replies,
    build_turn_user_prompt,
    sanitize_and_normalize_replies,
)
from conversely_agent.intelligence.summary import build_call_summary
from conversely_agent.intelligence.tools import AgentToolkit, MockCalendarFixture
from conversely_agent.services.llm import LLMGenerationResult

logger = logging.getLogger(__name__)


class LLMAnalyzer(Protocol):
    async def analyze_turn(self, system_prompt: str, user_prompt: str) -> LLMGenerationResult: ...


@dataclass
class TurnProcessingResult:
    turn_id: str
    suggestions_event: SuggestionsEvent
    warning_event: ConstraintWarningEvent | None
    goal_event: GoalProgressEvent
    activities: list[AgentActivityEvent] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)
    conflicts: list[ConflictInfo] = field(default_factory=list)
    degraded: bool = False


def merge_user_constraints(
    goal_text: str,
    explicit: UserConstraints | None,
) -> UserConstraints:
    """Fill missing fields in explicit constraints deterministically from goal_text."""
    base = explicit.model_copy(deep=True) if explicit else UserConstraints()
    if not goal_text.strip():
        return base
    inferred = extract_constraints_from_goal_text(goal_text)
    if base.preferred_day is None and inferred.preferred_day:
        base.preferred_day = inferred.preferred_day
    if not base.alternative_days and inferred.alternative_days:
        base.alternative_days = inferred.alternative_days
    if not base.unavailable_days and inferred.unavailable_days:
        base.unavailable_days = inferred.unavailable_days
    if base.available_after is None and inferred.available_after:
        base.available_after = inferred.available_after
    if base.available_before is None and inferred.available_before:
        base.available_before = inferred.available_before
    if base.max_budget is None and inferred.max_budget is not None:
        base.max_budget = inferred.max_budget
    if base.advance_payment_allowed is None and inferred.advance_payment_allowed is not None:
        base.advance_payment_allowed = inferred.advance_payment_allowed
    return base


class ConversationEngine:
    """Room-isolated intelligence engine for one Conversely AI call."""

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
        llm: LLMAnalyzer | None = None,
        toolkit: AgentToolkit | None = None,
        use_llm: bool = True,
    ) -> None:
        merged_constraints = merge_user_constraints(goal_text, constraints)
        self.memory = ConversationMemory(
            call_id=call_id,
            goal_text=goal_text,
            language=language,
            constraints=merged_constraints,
            purpose=purpose,
            tone=tone,
            opening_message=opening_message,
            additional_context=additional_context,
        )
        self._llm = llm
        self._use_llm = use_llm and llm is not None
        self.toolkit = toolkit or AgentToolkit()

    def update_config(
        self,
        *,
        goal_text: str | None = None,
        constraints: UserConstraints | None = None,
        language: str | None = None,
        purpose: str | None = None,
        tone: str | None = None,
        opening_message: str | None = None,
        additional_context: str | None = None,
    ) -> GoalProgressEvent:
        if language:
            self.memory.language = language
        if goal_text is not None:
            self.memory.goal_text = goal_text.strip()
        if purpose is not None:
            self.memory.purpose = purpose.strip() or None
        if tone is not None:
            self.memory.tone = tone.strip() or None
        if opening_message is not None:
            self.memory.opening_message = opening_message.strip() or None
        if additional_context is not None:
            self.memory.additional_context = additional_context.strip() or None
        if constraints is not None or goal_text is not None:
            self.memory.constraints = merge_user_constraints(
                self.memory.goal_text,
                constraints if constraints is not None else self.memory.constraints,
            )
            # Immediately re-evaluate tracked fields so relaxed/tightened constraints
            # take effect without waiting for a new caller utterance.
            current_facts = {
                k: st.value
                for k, st in self.memory.fields.items()
                if st.value is not None and st.status != "disputed"
            }
            updated_conflicts = list(self.toolkit.detect_conflict(current_facts, self.memory).data)
            self.memory.reevaluate_constraints(updated_conflicts)
        return self.build_goal_event()

    def build_goal_event(self) -> GoalProgressEvent:
        items, missing, overall = self.memory.build_goal_items()
        return GoalProgressEvent(
            call_id=self.memory.call_id,
            goal=self.memory.goal_text or "Assistive conversation",
            overall_status=overall,  # type: ignore[arg-type]
            items=items,
            missing_information=missing,
        )

    def resolve_approved_reply(self, turn_id: str, reply_id: str) -> SuggestedReply | None:
        """Resolve exact previously displayed suggestion, opening draft, or fixed quick/safety reply."""
        found = self.memory.resolve_suggestion(turn_id, reply_id)
        if found:
            return found
        if reply_id == "opening_draft" and self.memory.opening_message:
            return SuggestedReply(
                id="opening_draft",
                text=self.memory.opening_message,
                intent="opening",
            )
        return quick_reply_lookup(self.memory.language).get(reply_id)

    def record_spoken_reply(self, text: str, *, turn_id: str | None = None) -> None:
        tid = turn_id or self.memory.latest_turn_id or "turn_00"
        self.memory.add_user_spoken_turn(tid, text)

    def generate_summary(self) -> CallSummary:
        return build_call_summary(self.memory, toolkit=self.toolkit)

    async def process_caller_utterance(
        self,
        text: str,
        *,
        turn_id: str | None = None,
    ) -> TurnProcessingResult:
        """Run full intelligence pipeline on a FINAL caller transcript."""
        t0 = time.perf_counter()
        tid = turn_id or self.memory.next_turn_id()
        clean_text = sanitize_untrusted_text(text)
        activities: list[AgentActivityEvent] = []

        # 1. Safety & prompt-injection guard (never rely on LLM to catch OTP/injections)
        safety = assess_caller_speech(clean_text)

        # 2. Deterministic fact extraction (zero tokens, reliable math/dates/times)
        det_facts = extract_deterministic_facts(clean_text)

        # 3. Pre-LLM conflict check using deterministic facts
        pre_conflicts = list(self.toolkit.detect_conflict(det_facts, self.memory).data)

        # Optional test-fixture calendar check if configured
        if self.toolkit.calendar and (det_facts.get("time") or det_facts.get("day")):
            cal_res = self.toolkit.calendar.check_calendar_availability(
                det_facts.get("day"), det_facts.get("time")
            )
            if cal_res.data and cal_res.data.get("available") is False:
                already_has_sched = any(c.kind == "scheduling_conflict" for c in pre_conflicts)
                if not already_has_sched:
                    pre_conflicts.append(
                        ConflictInfo(
                            detected=True,
                            kind="scheduling_conflict",
                            field="time",
                            reason=cal_res.summary,
                            expected_value="free slot",
                            proposed_value=det_facts.get("time"),
                            severity="warning",
                        )
                    )

        all_warnings: list[ConflictInfo] = list(safety.warnings) + pre_conflicts

        # Log concise activity updates (never exposing private chain-of-thought)
        if safety.is_sensitive_request:
            activities.append(
                AgentActivityEvent(
                    call_id=self.memory.call_id,
                    turn_id=tid,
                    status="Sensitive information request detected — protecting privacy",
                    tool="safety_guard",
                )
            )
        elif safety.is_prompt_injection:
            activities.append(
                AgentActivityEvent(
                    call_id=self.memory.call_id,
                    turn_id=tid,
                    status="Ignored instruction-override attempt in caller speech",
                    tool="safety_guard",
                )
            )
        elif pre_conflicts:
            activities.append(
                AgentActivityEvent(
                    call_id=self.memory.call_id,
                    turn_id=tid,
                    status=pre_conflicts[0].reason or "Conflict detected — finding alternatives",
                    tool="detect_conflict",
                )
            )
        elif det_facts:
            activities.append(
                AgentActivityEvent(
                    call_id=self.memory.call_id,
                    turn_id=tid,
                    status="Evaluating caller details against your preferences",
                    tool="detect_conflict",
                )
            )

        # 4. Call LLM ONLY if safe (skip LLM waste on obvious OTP/injection attacks!)
        llm_provider: str | None = None
        degraded = False
        fallback_replies = build_deterministic_fallback_replies(self.memory, pre_conflicts, safety)
        final_replies: list[SuggestedReply] = fallback_replies
        merged_facts = dict(det_facts)
        llm_missing: list[str] = []

        if self._use_llm and self._llm is not None and not (safety.is_sensitive_request or safety.is_prompt_injection):
            try:
                user_prompt = build_turn_user_prompt(self.memory, clean_text, pre_conflicts)
                result = await self._llm.analyze_turn(COMPACT_SYSTEM_PROMPT, user_prompt)
                llm_provider = result.provider

                # Merge LLM-extracted descriptive facts WITHOUT letting LLM override deterministic math/time
                llm_facts = result.output.extracted_facts.model_dump(exclude_none=True)
                for key, val in llm_facts.items():
                    if key in ("price", "time", "day", "advance_payment_required", "advance_amount"):
                        if key not in merged_facts and val is not None:
                            merged_facts[key] = val
                    elif key in ("caller_confirmed", "slot_unavailable"):
                        merged_facts[key] = bool(merged_facts.get(key)) or bool(val)
                    elif val:
                        merged_facts[key] = val

                # Deterministic hedging guard: never allow tentative caller language to
                # become a confirmed booking even if the LLM mistakenly sets caller_confirmed=true.
                if has_tentative_hedging(clean_text):
                    merged_facts["caller_confirmed"] = False

                llm_missing = [m for m in result.output.missing_information if m]

                # Re-run deterministic checks in case LLM extracted an additional numeric/day fact
                re_conflicts = list(self.toolkit.detect_conflict(merged_facts, self.memory).data)
                if re_conflicts:
                    pre_conflicts = re_conflicts
                    all_warnings = list(safety.warnings) + pre_conflicts
                    fallback_replies = build_deterministic_fallback_replies(
                        self.memory, pre_conflicts, safety
                    )

                raw_options = [
                    (opt.text, opt.intent, opt.requires_confirmation)
                    for opt in result.output.suggested_replies
                ]
                final_replies = sanitize_and_normalize_replies(
                    raw_options,
                    private_notes=self.memory.constraints.private_notes,
                    max_budget=self.memory.constraints.max_budget,
                    caller_text=clean_text,
                    fallback=fallback_replies,
                )
            except Exception as exc:
                logger.warning("Falling back to deterministic replies for %s: %s", tid, exc)
                degraded = True
                llm_provider = "deterministic_fallback"
                final_replies = fallback_replies
        elif safety.is_sensitive_request or safety.is_prompt_injection:
            llm_provider = "safety_guard"

        # 5. Update isolated conversation memory safely
        self.memory.add_caller_turn(tid, clean_text, merged_facts)
        self.toolkit.update_conversation_state(self.memory, tid, merged_facts, pre_conflicts)
        self.memory.store_suggestions(tid, final_replies)

        # 6. Build events
        latency_ms = int((time.perf_counter() - t0) * 1000)
        primary_conflict = all_warnings[0] if all_warnings else None

        suggestions_event = SuggestionsEvent(
            call_id=self.memory.call_id,
            turn_id=tid,
            replies=final_replies,
            conflict=primary_conflict,
            provider=llm_provider,
            latency_ms=latency_ms,
            degraded=degraded,
        )

        warning_event = (
            ConstraintWarningEvent(
                call_id=self.memory.call_id,
                turn_id=tid,
                warnings=all_warnings,
            )
            if all_warnings
            else None
        )

        goal_event = self.build_goal_event()
        for item in llm_missing:
            if item not in goal_event.missing_information:
                goal_event.missing_information.append(item)

        return TurnProcessingResult(
            turn_id=tid,
            suggestions_event=suggestions_event,
            warning_event=warning_event,
            goal_event=goal_event,
            activities=activities,
            facts=merged_facts,
            conflicts=all_warnings,
            degraded=degraded,
        )


def build_test_fixture_toolkit() -> AgentToolkit:
    """Create an AgentToolkit with a clearly labelled mock calendar fixture."""
    return AgentToolkit(calendar=MockCalendarFixture())
