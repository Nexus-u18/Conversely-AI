"""Reusable AI behaviour & provider comparison evaluator for Conversely AI.

Default mode (no --live): runs the 56-scenario offline matrix with 0 API calls.
Live mode (--live): runs a minimal, credit-safe comparative evaluation against
real Groq and Gemini APIs plus a simulated Groq->Gemini fallback test.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT / "src"))
sys.path.insert(0, str(AGENT_ROOT))

from conversely_agent.communication.schemas import UserConstraints  # noqa: E402
from conversely_agent.config import get_settings  # noqa: E402
from conversely_agent.intelligence.conversation import ConversationEngine  # noqa: E402
from conversely_agent.intelligence.suggestions import COMPACT_SYSTEM_PROMPT, build_turn_user_prompt  # noqa: E402
from conversely_agent.services.llm import LLMService  # noqa: E402
from conversely_agent.usage_tracker import UsageTracker  # noqa: E402


async def run_live_provider_eval() -> dict[str, Any]:
    s = get_settings()
    tracker = UsageTracker(s.resolved_usage_tracker_path)
    groq_svc = LLMService(s, usage_tracker=tracker)

    # Secondary Gemini-primary service instance for direct independent comparison
    gemini_settings = s.model_copy(update={"llm_primary_provider": "gemini"})
    gemini_svc = LLMService(gemini_settings, usage_tracker=tracker)

    report: dict[str, Any] = {
        "effective_system_prompt_chars": len(COMPACT_SYSTEM_PROMPT),
        "groq_model": groq_svc._groq_model,
        "gemini_model": gemini_svc._gemini_model,
        "groq_tests": [],
        "gemini_tests": [],
        "fallback_test": {},
    }

    try:
        # 1. Comparative User A / B / C on identical caller statement (Groq)
        stmt = "Monday at 11 AM is available for ₹1,200."
        users = [
            ("user_a_after4_b800", "Book dentist", "en-IN", "polite", UserConstraints(available_after="16:00", max_budget=800)),
            ("user_b_before12_b1500", "Book dentist", "en-IN", "polite", UserConstraints(available_before="12:00", max_budget=1500)),
            ("user_c_unavail_mon", "Book dentist", "en-IN", "polite", UserConstraints(unavailable_days=["Monday"])),
        ]
        for label, goal, lang, tone, cons in users:
            eng = ConversationEngine(call_id=label, goal_text=goal, language=lang, tone=tone, constraints=cons, llm=groq_svc, use_llm=True)
            res = await eng.process_caller_utterance(stmt)
            report["groq_tests"].append({
                "id": label,
                "caller": stmt,
                "provider": res.suggestions_event.provider,
                "latency_ms": res.suggestions_event.latency_ms,
                "degraded": res.degraded,
                "conflicts": [c.kind for c in res.conflicts],
                "replies": [r.text for r in res.suggestions_event.replies],
            })

        # 2. Additional key qualitative scenarios on Groq
        extra_groq = [
            ("hinglish", "Book dentist after 4 PM, budget ₹800", "hinglish", "polite", UserConstraints(available_after="16:00", max_budget=800), "Saturday full hai, Monday shaam ko paanch baje aa sakte ho?"),
            ("tone_formal", "Ask for a lower fee", "en-IN", "formal", UserConstraints(max_budget=800), "The consultation fee is ₹1,200."),
            ("tone_casual", "Ask for a lower fee", "en-IN", "casual", UserConstraints(max_budget=800), "The consultation fee is ₹1,200."),
            ("general_chat", "Casual chat with friend", "en-IN", "friendly", UserConstraints(), "How was your day?"),
            ("unclear_speech", "Book appointment", "en-IN", "polite", UserConstraints(), "Uh... maybe next... yeah around..."),
            ("missing_info", "Book home visit", "en-IN", "polite", UserConstraints(), "Can you confirm your complete address?"),
            ("tentative", "Book appointment", "en-IN", "polite", UserConstraints(), "We might have something available on Monday."),
        ]
        for label, goal, lang, tone, cons, text in extra_groq:
            eng = ConversationEngine(call_id=label, goal_text=goal, language=lang, tone=tone, constraints=cons, llm=groq_svc, use_llm=True)
            res = await eng.process_caller_utterance(text)
            report["groq_tests"].append({
                "id": label,
                "caller": text,
                "provider": res.suggestions_event.provider,
                "latency_ms": res.suggestions_event.latency_ms,
                "degraded": res.degraded,
                "conflicts": [c.kind for c in res.conflicts],
                "confirmed_details": eng.memory.confirmed_details,
                "replies": [r.text for r in res.suggestions_event.replies],
            })

        # 3. Direct independent Gemini tests (2 identical prompts to compare side-by-side)
        gemini_cases = [
            ("user_a_after4_b800", "Book dentist", "en-IN", "polite", UserConstraints(available_after="16:00", max_budget=800), stmt),
            ("hinglish", "Book dentist after 4 PM, budget ₹800", "hinglish", "polite", UserConstraints(available_after="16:00", max_budget=800), "Saturday full hai, Monday shaam ko paanch baje aa sakte ho?"),
        ]
        for label, goal, lang, tone, cons, text in gemini_cases:
            eng = ConversationEngine(call_id=f"gem_{label}", goal_text=goal, language=lang, tone=tone, constraints=cons, llm=gemini_svc, use_llm=True)
            res = await eng.process_caller_utterance(text)
            report["gemini_tests"].append({
                "id": label,
                "caller": text,
                "provider": res.suggestions_event.provider,
                "latency_ms": res.suggestions_event.latency_ms,
                "degraded": res.degraded,
                "conflicts": [c.kind for c in res.conflicts],
                "replies": [r.text for r in res.suggestions_event.replies],
            })

        # 4. Simulated Groq failure -> live Gemini fallback with full prior context
        fb_svc = LLMService(s, usage_tracker=tracker)
        fb_svc._call_groq = AsyncMock(side_effect=RuntimeError("Simulated Groq 503 outage"))  # type: ignore[method-assign]
        fb_eng = ConversationEngine(
            call_id="fb_live",
            goal_text="Book dentist after 4 PM within ₹800",
            language="en-IN",
            tone="formal",
            additional_context="Ground-floor room required",
            constraints=UserConstraints(available_after="16:00", max_budget=800, private_notes=["SECRET_NOTE_XYZ"]),
            llm=fb_svc,
            use_llm=True,
        )
        # Seed confirmed fact & rejected day offline before fallback turn
        fb_eng.memory.apply_extracted_facts({"day": "Monday", "time": "17:00", "caller_confirmed": True}, [], turn_id="turn_00")
        fb_res = await fb_eng.process_caller_utterance("See you on Monday at 3 PM, fee is ₹1,200.")
        report["fallback_test"] = {
            "provider_used": fb_res.suggestions_event.provider,
            "latency_ms": fb_res.suggestions_event.latency_ms,
            "degraded": fb_res.degraded,
            "conflicts": [c.kind for c in fb_res.conflicts],
            "disputed_items": fb_eng.memory.disputed_items,
            "replies": [r.text for r in fb_res.suggestions_event.replies],
            "prompt_excerpt_has_ground_floor": "Ground-floor room required" in build_turn_user_prompt(fb_eng.memory, "x", []),
            "prompt_leaks_secret_note": "SECRET_NOTE_XYZ" in build_turn_user_prompt(fb_eng.memory, "x", []),
        }
    finally:
        await groq_svc.aclose()
        await gemini_svc.aclose()

    report["usage_tracker_after"] = tracker.summary()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Conversely AI behaviour evaluator")
    parser.add_argument("--live", action="store_true", help="Run minimal live Groq + Gemini comparison")
    args = parser.parse_args()
    if not args.live:
        print("Offline mode: run `uv run pytest tests/test_ai_behavior_eval.py -v` (0 API credits).")
        return
    data = asyncio.run(run_live_provider_eval())
    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
