"""Offline unit tests for deterministic constraint extraction & contradiction checks."""

from __future__ import annotations

from conversely_agent.communication.schemas import UserConstraints
from conversely_agent.intelligence.constraints import (
    check_advance_payment,
    check_budget,
    check_time_availability,
    detect_contradiction,
    evaluate_all_constraints,
    extract_constraints_from_goal_text,
    extract_deterministic_facts,
    parse_time_to_24h,
)
from conversely_agent.intelligence.tools import AgentToolkit, MockCalendarFixture


def test_extract_constraints_from_dentist_goal() -> None:
    goal = (
        "I want to book a dentist appointment on Saturday or Monday after 4 PM. "
        "My maximum budget is ₹800 and I do not want to pay an advance."
    )
    c = extract_constraints_from_goal_text(goal)
    assert c.preferred_day == "Saturday"
    assert "Monday" in c.alternative_days
    assert c.available_after == "16:00"
    assert c.max_budget == 800.0
    assert c.advance_payment_allowed is False


def test_time_parsing_variants() -> None:
    assert parse_time_to_24h("4 PM") == "16:00"
    assert parse_time_to_24h("11:30 am") == "11:30"
    assert parse_time_to_24h("16:45") == "16:45"
    assert parse_time_to_24h("shaam 5 baje") == "17:00"
    assert parse_time_to_24h("12 AM") == "00:00"
    assert parse_time_to_24h("12 PM") == "12:00"


def test_time_outside_user_availability() -> None:
    constraints = UserConstraints(
        preferred_day="Saturday",
        alternative_days=["Monday"],
        available_after="16:00",
    )
    conflicts = check_time_availability("11:00", "Monday", constraints)
    assert any(c.kind == "time_conflict" for c in conflicts)


def test_fee_exceeding_budget() -> None:
    conflict = check_budget(1200, 800, "INR")
    assert conflict is not None
    assert conflict.kind == "budget_conflict"
    assert conflict.difference == 400.0


def test_fee_exactly_matching_budget_passes() -> None:
    assert check_budget(800, 800, "INR") is None


def test_advance_payment_conflict() -> None:
    conflict = check_advance_payment(True, 200, False, "INR")
    assert conflict is not None
    assert conflict.kind == "advance_payment_conflict"
    assert conflict.difference == 200


def test_no_advance_passes() -> None:
    assert check_advance_payment(False, None, False, "INR") is None


def test_blocked_calendar_slot_conflict() -> None:
    constraints = UserConstraints(blocked_slots=["Monday 17:00"])
    conflicts = check_time_availability("5 PM", "Monday", constraints)
    assert any(c.kind == "scheduling_conflict" for c in conflicts)


def test_mock_calendar_fixture_clearly_marked() -> None:
    kit = AgentToolkit(calendar=MockCalendarFixture(["Monday 17:00"]))
    res = kit.calendar.check_calendar_availability("Monday", "5 PM")
    assert res.is_mock_fixture is True
    assert res.data["available"] is False


def test_contradiction_detected_when_confirmed_time_changes() -> None:
    confirmed = {"day": "Monday", "time": "17:00"}
    new_facts = extract_deterministic_facts("See you on Monday at 3 PM!")
    contradictions = detect_contradiction(confirmed, new_facts)
    assert len(contradictions) == 1
    assert contradictions[0].kind == "contradiction"
    assert contradictions[0].field == "time"
    assert contradictions[0].expected_value == "17:00"
    assert contradictions[0].proposed_value == "15:00"


def test_extract_hinglish_availability() -> None:
    facts = extract_deterministic_facts("Saturday ko slot available nahi hai, Monday shaam 6 baje aa sakte ho?")
    assert facts.get("slot_unavailable") is True
    assert facts.get("time") == "18:00"


def test_combined_budget_and_advance_extraction() -> None:
    facts = extract_deterministic_facts("Consultation fee is ₹1,200 with a ₹200 advance.")
    assert facts.get("price") == 1200.0
    assert facts.get("advance_amount") == 200.0
    constraints = UserConstraints(max_budget=800, advance_payment_allowed=False)
    conflicts = evaluate_all_constraints(facts, constraints, {})
    kinds = {c.kind for c in conflicts}
    assert "budget_conflict" in kinds
    assert "advance_payment_conflict" in kinds


def test_unavailable_day_tracked_separately_from_proposed_day() -> None:
    facts = extract_deterministic_facts("Saturday is completely booked. Can you come on Monday at 11 AM?")
    assert facts.get("unavailable_day") == "Saturday"
    assert facts.get("day") == "Monday"
    assert facts.get("time") == "11:00"
    assert facts.get("caller_confirmed") is not True


def test_word_spelled_time_and_simple_is_booked() -> None:
    assert parse_time_to_24h("Monday at eleven a.m.") == "11:00"
    assert parse_time_to_24h("four thirty pm") == "16:30"
    facts = extract_deterministic_facts("Saturday is booked. Monday at eleven a.m. is free for 1000 rupees.")
    assert facts.get("slot_unavailable") is True
    assert facts.get("unavailable_day") == "Saturday"
    assert facts.get("caller_confirmed") is not True
    assert facts.get("time") == "11:00"
    assert facts.get("price") == 1000.0
