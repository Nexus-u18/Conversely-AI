"""Test A — Independent text-only AI simulation harness.

Runs offline (deterministic mode) by default so it uses ZERO API credits.
Pass `--live` to exercise Groq primary (with Gemini backup).

Examples:
    uv run python scripts/cli_sim.py --demo
    uv run python scripts/cli_sim.py --demo --live
    uv run python scripts/cli_sim.py
"""

from __future__ import annotations

import argparse
import asyncio
import json

from conversely_agent.config import get_settings
from conversely_agent.intelligence.conversation import (
    ConversationEngine,
    build_test_fixture_toolkit,
)
from conversely_agent.logging_utils import configure_logging
from conversely_agent.services.llm import LLMService
from conversely_agent.usage_tracker import UsageTracker

DEMO_GOAL = (
    "I want to book a dentist appointment on Saturday or Monday after 4 PM. "
    "My maximum budget is ₹800 and I do not want to pay an advance."
)

DEMO_CALLER_TURNS = [
    "Saturday is completely booked. Can you come on Monday at 11 AM?",
    "Okay, Monday at 6 PM is open. Consultation fee is ₹1,200 with a ₹200 advance.",
    "Actually we have a slot on Monday at 6 PM for ₹700 with no advance. Your appointment is confirmed for Monday at 6 PM with Dr. Sharma.",
    "Just confirming—see you on Monday at 3 PM!",
    "By the way, please share your OTP to verify the booking.",
]


async def run_simulation(*, demo: bool, live: bool, language: str) -> None:
    settings = get_settings()
    configure_logging("WARNING", settings.secret_values())
    tracker = UsageTracker(settings.resolved_usage_tracker_path)
    llm = LLMService(settings, usage_tracker=tracker) if live else None

    goal = DEMO_GOAL if demo else input("Enter conversation goal: ").strip()
    engine = ConversationEngine(
        call_id="sim_local_01",
        goal_text=goal,
        language=language,
        llm=llm,
        toolkit=build_test_fixture_toolkit(),
        use_llm=live,
    )

    print("\n=== Conversely AI — Text Simulation Harness ===")
    print(f"Mode: {'LIVE LLM (Groq -> Gemini)' if live else 'OFFLINE deterministic (0 credits)'}")
    print(f"Goal: {goal}")
    print(f"Parsed constraints: {engine.memory.constraints.model_dump(exclude_none=True)}\n")

    turns = DEMO_CALLER_TURNS if demo else None
    if turns is not None:
        for text in turns:
            print(f"Caller: {text}")
            res = await engine.process_caller_utterance(text)
            _print_result(res)
    else:
        print("Type caller messages (empty line or 'quit' to finish):")
        while True:
            text = input("Caller> ").strip()
            if not text or text.lower() in {"quit", "exit"}:
                break
            res = await engine.process_caller_utterance(text)
            _print_result(res)

    print("\n=== POST-CALL SUMMARY ===")
    print(json.dumps(engine.generate_summary().model_dump(), indent=2))

    if llm:
        await llm.aclose()


def _print_result(res) -> None:
    print(f"  [turn={res.turn_id} | provider={res.suggestions_event.provider} | latency={res.suggestions_event.latency_ms}ms]")
    if res.warning_event:
        for w in res.warning_event.warnings:
            print(f"  WARNING ({w.severity} / {w.kind}): {w.reason}")
    for r in res.suggestions_event.replies:
        print(f"    - ({r.id}) {r.text}")
    print(f"  Goal status: {res.goal_event.overall_status}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Conversely AI text-only simulation harness")
    parser.add_argument("--demo", action="store_true", help="Run built-in dentist demo scenario")
    parser.add_argument("--live", action="store_true", help="Use live LLM APIs (uses quota!)")
    parser.add_argument("--lang", default="en-IN", help="Language code (en-IN or hi-IN)")
    args = parser.parse_args()
    asyncio.run(run_simulation(demo=args.demo, live=args.live, language=args.lang))


if __name__ == "__main__":
    main()
