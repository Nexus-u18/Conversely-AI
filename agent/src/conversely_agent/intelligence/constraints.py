"""Deterministic Python constraint evaluation and contradiction detection.

Never rely solely on an LLM for math, budget comparisons, time comparisons,
boolean rules, or previously-confirmed field contradictions.
"""

from __future__ import annotations

import re
from typing import Any

from conversely_agent.communication.schemas import ConflictInfo, UserConstraints

DAYS_OF_WEEK = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

_DAY_ALIASES = {
    "mon": "monday",
    "tue": "tuesday",
    "tues": "tuesday",
    "wed": "wednesday",
    "thu": "thursday",
    "thur": "thursday",
    "thurs": "thursday",
    "fri": "friday",
    "sat": "saturday",
    "sun": "sunday",
}

_WORD_HOURS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}
_WORD_TIME_RE = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
    r"(?:\s+(thirty|fifteen|forty[- ]five))?\s*(a\.?m\.?|p\.?m\.?)\b",
    re.IGNORECASE,
)
_WORD_MINUTES = {"fifteen": 15, "thirty": 30, "forty five": 45, "forty-five": 45}
_TIME_12H_RE = re.compile(
    r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(a\.?m\.?|p\.?m\.?)\b",
    re.IGNORECASE,
)
_TIME_24H_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
_TIME_HI_RE = re.compile(
    r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*baje\b",
    re.IGNORECASE,
)
_MONEY_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d{1,2})?)|([\d,]+(?:\.\d{1,2})?)\s*(?:rupees|rs\.?|inr)\b",
    re.IGNORECASE,
)
_ADVANCE_RE = re.compile(
    r"\b(advance|deposit|booking fee|token amount|prepayment|upfront)\b",
    re.IGNORECASE,
)
_NO_ADVANCE_RE = re.compile(
    r"\b(no advance|without advance|zero advance|don'?t need.*advance|pay at (?:the )?(?:clinic|desk|counter|venue))\b",
    re.IGNORECASE,
)


def normalize_day(value: str | None) -> str | None:
    if not value:
        return None
    low = value.strip().lower()
    if low in DAYS_OF_WEEK:
        return low.capitalize()
    if low in _DAY_ALIASES:
        return _DAY_ALIASES[low].capitalize()
    for day in DAYS_OF_WEEK:
        if day in low:
            return day.capitalize()
    return None


def parse_time_to_24h(value: str | None) -> str | None:
    """Convert common time expressions ('4 PM', '11:30 am', '16:00', 'shaam 5 baje') to HH:MM."""
    if not value:
        return None
    low = value.strip().lower()

    m12 = _TIME_12H_RE.search(low)
    if m12:
        hour = int(m12.group(1))
        minute = int(m12.group(2) or 0)
        meridiem = m12.group(3).replace(".", "").lower()
        if meridiem == "pm" and hour != 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}"

    mw = _WORD_TIME_RE.search(low)
    if mw:
        hour = _WORD_HOURS[mw.group(1).lower()]
        minute = _WORD_MINUTES.get((mw.group(2) or "").lower(), 0)
        meridiem = mw.group(3).replace(".", "").lower()
        if meridiem == "pm" and hour != 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}"

    m24 = _TIME_24H_RE.search(low)
    if m24:
        return f"{int(m24.group(1)):02d}:{int(m24.group(2)):02d}"

    mhi = _TIME_HI_RE.search(low)
    if mhi:
        hour = int(mhi.group(1))
        minute = int(mhi.group(2) or 0)
        if any(w in low for w in ("shaam", "evening", "raat", "afternoon", "dopahar")) and hour < 12:
            hour += 12
        return f"{hour:02d}:{minute:02d}"

    return None


def time_to_minutes(hhmm: str | None) -> int | None:
    normalized = parse_time_to_24h(hhmm)
    if not normalized:
        return None
    parts = normalized.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def format_hhmm_friendly(hhmm: str | None) -> str:
    if not hhmm:
        return ""
    mins = time_to_minutes(hhmm)
    if mins is None:
        return hhmm
    hour, minute = divmod(mins, 60)
    suffix = "AM" if hour < 12 else "PM"
    hour12 = hour % 12 or 12
    return f"{hour12}:{minute:02d} {suffix}" if minute else f"{hour12} {suffix}"


def extract_deterministic_facts(text: str) -> dict[str, Any]:
    """Extract unambiguous day, time, money, and advance-payment mentions with regex."""
    low = (text or "").lower()
    facts: dict[str, Any] = {}

    # Scan days in order of appearance so "Saturday is booked. Monday at 11 AM?"
    # doesn't misidentify Monday as the first-mentioned day.
    day_matches = [
        m.group(1).capitalize()
        for m in re.finditer(
            r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            low,
        )
    ]
    if day_matches:
        # Prefer the day in the proposed/later clause when first sentence rejects another day
        facts["day"] = day_matches[-1] if len(day_matches) > 1 and _is_clause_unavailable(low, day_matches[0]) else day_matches[0]
        if len(day_matches) > 1 and _is_clause_unavailable(low, day_matches[0]):
            facts["unavailable_day"] = day_matches[0]

    parsed_time = parse_time_to_24h(text)
    if parsed_time:
        facts["time"] = parsed_time

    amounts: list[float] = []
    for match in _MONEY_RE.finditer(text or ""):
        raw_num = (match.group(1) or match.group(2) or "").replace(",", "")
        try:
            amounts.append(float(raw_num))
        except ValueError:
            continue

    if _NO_ADVANCE_RE.search(low):
        facts["advance_payment_required"] = False
    elif _ADVANCE_RE.search(low):
        facts["advance_payment_required"] = True
        adv_amt = _extract_advance_amount(text or "")
        if adv_amt is not None:
            facts["advance_amount"] = adv_amt
        elif len(amounts) == 1 and "fee" not in low and "total" not in low and "charge" not in low:
            facts["advance_amount"] = amounts[0]

    if amounts and not (facts.get("advance_payment_required") and len(amounts) == 1 and "fee" not in low and "total" not in low and "charge" not in low):
        # When caller says "fee is ₹1,200 with ₹200 advance", pick the largest as fee/price.
        facts["price"] = max(amounts)

    # Detect explicit confirmation phrasing — NEVER treat "<day> is booked" (unavailable!) as confirmation
    _unavail_pat = re.compile(
        r"\b(fully booked|completely booked|already booked|not booked|is booked|are booked|no slots?|not available|unavailable|nahi hai|band hai)\b",
        re.IGNORECASE,
    )
    if _unavail_pat.search(low):
        facts["slot_unavailable"] = True
        if "unavailable_day" not in facts and day_matches:
            facts["unavailable_day"] = day_matches[0]

    # Confirmation only when explicit positive booking/confirmation wording is present
    if re.search(
        r"\b(confirmed?|appointment is booked|slot is booked for you|booking is confirmed|locked in|fixed|see you on|all set for)\b",
        low,
    ) and not re.search(r"\b(is booked\b(?!\s+for\s+you)|fully booked|completely booked|already booked|not booked)\b", low):
        facts["caller_confirmed"] = True

    return facts


def _is_clause_unavailable(low_text: str, day_name: str) -> bool:
    for clause in re.split(r"[.!?;]", low_text):
        if day_name.lower() in clause and re.search(
            r"\b(fully booked|completely booked|already booked|is booked|are booked|no slots?|not available|unavailable|nahi hai|band hai)\b",
            clause,
        ):
            return True
    return False


def _extract_advance_amount(text: str) -> float | None:
    patterns = (
        re.compile(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d{1,2})?)\s*(?:as\s+)?(?:advance|deposit|booking fee|token amount|upfront)", re.IGNORECASE),
        re.compile(r"(?:advance|deposit|booking fee|token amount|upfront)\s*(?:of|is|:)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d{1,2})?)", re.IGNORECASE),
    )
    for pat in patterns:
        m = pat.search(text)
        if m:
            try:
                return float(m.group(1).replace(",", ""))
            except ValueError:
                continue
    return None


def check_budget(
    proposed_price: float | None,
    max_budget: float | None,
    currency: str = "INR",
) -> ConflictInfo | None:
    """Deterministically compare proposed price against max budget."""
    if proposed_price is None or max_budget is None:
        return None
    if proposed_price > max_budget:
        diff = round(proposed_price - max_budget, 2)
        sym = "₹" if currency.upper() == "INR" else f"{currency} "
        return ConflictInfo(
            detected=True,
            kind="budget_conflict",
            field="price",
            reason=(
                f"Proposed amount ({sym}{proposed_price:g}) exceeds your budget "
                f"({sym}{max_budget:g}) by {sym}{diff:g}."
            ),
            expected_value=max_budget,
            proposed_value=proposed_price,
            difference=diff,
            severity="warning",
        )
    return None


def check_advance_payment(
    advance_required: bool | None,
    advance_amount: float | None,
    advance_allowed: bool | None,
    currency: str = "INR",
) -> ConflictInfo | None:
    """Deterministically enforce advance-payment preference."""
    if advance_allowed is not False or advance_required is not True:
        return None
    sym = "₹" if currency.upper() == "INR" else f"{currency} "
    amt_str = f" of {sym}{advance_amount:g}" if advance_amount is not None else ""
    return ConflictInfo(
        detected=True,
        kind="advance_payment_conflict",
        field="advance_payment",
        reason=f"Caller requested an advance payment{amt_str}, which violates your no-advance rule.",
        expected_value=False,
        proposed_value=True if advance_amount is None else advance_amount,
        difference=advance_amount,
        severity="warning",
    )


def check_time_availability(
    proposed_time: str | None,
    proposed_day: str | None,
    constraints: UserConstraints,
) -> list[ConflictInfo]:
    """Deterministically check time window, blocked calendar slots, and day match."""
    conflicts: list[ConflictInfo] = []
    prop_mins = time_to_minutes(proposed_time)
    prop_day = normalize_day(proposed_day)

    if prop_mins is not None:
        after_mins = time_to_minutes(constraints.available_after)
        before_mins = time_to_minutes(constraints.available_before)
        if after_mins is not None and prop_mins < after_mins:
            conflicts.append(
                ConflictInfo(
                    detected=True,
                    kind="time_conflict",
                    field="time",
                    reason=(
                        f"Proposed time ({format_hhmm_friendly(proposed_time)}) is earlier than "
                        f"your preferred window (after {format_hhmm_friendly(constraints.available_after)})."
                    ),
                    expected_value=f"after {constraints.available_after}",
                    proposed_value=parse_time_to_24h(proposed_time),
                    severity="warning",
                )
            )
        if before_mins is not None and prop_mins > before_mins:
            conflicts.append(
                ConflictInfo(
                    detected=True,
                    kind="time_conflict",
                    field="time",
                    reason=(
                        f"Proposed time ({format_hhmm_friendly(proposed_time)}) is later than "
                        f"your preferred window (before {format_hhmm_friendly(constraints.available_before)})."
                    ),
                    expected_value=f"before {constraints.available_before}",
                    proposed_value=parse_time_to_24h(proposed_time),
                    severity="warning",
                )
            )

        # Check blocked calendar slots (e.g. "17:00" or "Monday 17:00" or "Monday 5 PM")
        prop_hhmm = parse_time_to_24h(proposed_time)
        for slot in constraints.blocked_slots:
            slot_day = normalize_day(slot)
            slot_hhmm = parse_time_to_24h(slot)
            if slot_hhmm and slot_hhmm == prop_hhmm and (
                slot_day is None or prop_day is None or slot_day == prop_day
            ):
                label = f"{prop_day} " if prop_day else ""
                conflicts.append(
                    ConflictInfo(
                        detected=True,
                        kind="scheduling_conflict",
                        field="time",
                        reason=(
                            f"Scheduling conflict: {label}{format_hhmm_friendly(prop_hhmm)} "
                            "overlaps with an existing blocked calendar slot."
                        ),
                        expected_value="free slot",
                        proposed_value=f"{label}{prop_hhmm}".strip(),
                        severity="warning",
                    )
                )
                break

    # Check day constraint (only warn if preferred_day is set and proposed_day is neither preferred nor alternative)
    if prop_day and constraints.preferred_day:
        allowed_days = {normalize_day(constraints.preferred_day)}
        allowed_days.update(normalize_day(d) for d in constraints.alternative_days)
        allowed_days.discard(None)
        if allowed_days and prop_day not in allowed_days:
            allowed_str = ", ".join(sorted(allowed_days))
            conflicts.append(
                ConflictInfo(
                    detected=True,
                    kind="day_conflict",
                    field="day",
                    reason=(
                        f"Proposed day ({prop_day}) is not in your preferred/alternative days ({allowed_str})."
                    ),
                    expected_value=sorted(allowed_days),
                    proposed_value=prop_day,
                    severity="info",
                )
            )

    return conflicts


def detect_contradiction(
    confirmed_fields: dict[str, Any],
    new_facts: dict[str, Any],
) -> list[ConflictInfo]:
    """Detect when a newly mentioned value contradicts a previously confirmed value."""
    contradictions: list[ConflictInfo] = []
    watched_fields = {
        "day": lambda v: normalize_day(str(v)) if v else None,
        "time": lambda v: parse_time_to_24h(str(v)) if v else None,
        "price": lambda v: float(v) if v is not None else None,
        "advance_payment_required": lambda v: bool(v) if v is not None else None,
    }

    for field_name, normalizer in watched_fields.items():
        if field_name not in confirmed_fields or field_name not in new_facts:
            continue
        prev_raw = confirmed_fields[field_name]
        curr_raw = new_facts[field_name]
        if prev_raw is None or curr_raw is None:
            continue
        try:
            prev_val = normalizer(prev_raw)
            curr_val = normalizer(curr_raw)
        except (TypeError, ValueError):
            continue
        if prev_val is None or curr_val is None or prev_val == curr_val:
            continue

        if field_name == "time":
            prev_disp = format_hhmm_friendly(str(prev_val))
            curr_disp = format_hhmm_friendly(str(curr_val))
            reason = (
                f"Contradiction detected: the previously confirmed time was {prev_disp}, "
                f"but the caller has now mentioned {curr_disp}."
            )
        elif field_name == "price":
            reason = (
                f"Contradiction detected: the previously confirmed price was ₹{prev_val:g}, "
                f"but the caller has now mentioned ₹{curr_val:g}."
            )
        elif field_name == "day":
            reason = (
                f"Contradiction detected: the previously confirmed day was {prev_val}, "
                f"but the caller has now mentioned {curr_val}."
            )
        else:
            reason = (
                f"Contradiction detected on '{field_name}': previously confirmed {prev_val}, "
                f"now mentioned {curr_val}."
            )

        contradictions.append(
            ConflictInfo(
                detected=True,
                kind="contradiction",
                field=field_name,
                reason=reason,
                expected_value=prev_val,
                proposed_value=curr_val,
                severity="critical",
            )
        )

    return contradictions


def evaluate_all_constraints(
    facts: dict[str, Any],
    constraints: UserConstraints,
    confirmed_fields: dict[str, Any],
) -> list[ConflictInfo]:
    """Run all deterministic constraint and contradiction checks."""
    conflicts: list[ConflictInfo] = []

    conflicts.extend(detect_contradiction(confirmed_fields, facts))

    budget_c = check_budget(facts.get("price"), constraints.max_budget, constraints.currency)
    if budget_c:
        conflicts.append(budget_c)

    adv_c = check_advance_payment(
        facts.get("advance_payment_required"),
        facts.get("advance_amount"),
        constraints.advance_payment_allowed,
        constraints.currency,
    )
    if adv_c:
        conflicts.append(adv_c)

    conflicts.extend(
        check_time_availability(
            facts.get("time"),
            facts.get("day"),
            constraints,
        )
    )
    return conflicts


def extract_constraints_from_goal_text(goal_text: str) -> UserConstraints:
    """Lightweight deterministic parser for pre-call goal text (zero LLM tokens)."""
    text = goal_text or ""
    low = text.lower()

    found_days: list[str] = []
    for match in re.finditer(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", low):
        d = match.group(1).capitalize()
        if d not in found_days:
            found_days.append(d)

    preferred_day = found_days[0] if found_days else None
    alternative_days = found_days[1:] if len(found_days) > 1 else []

    available_after: str | None = None
    m_after = re.search(
        r"\bafter\s+((?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*(?:a\.?m\.?|p\.?m\.?)?|(?:[01]?\d|2[0-3]):[0-5]\d)",
        low,
    )
    if m_after:
        raw_t = m_after.group(1).strip()
        if not re.search(r"am|pm|:", raw_t):
            raw_t += " pm"
        available_after = parse_time_to_24h(raw_t)

    available_before: str | None = None
    m_before = re.search(
        r"\bbefore\s+((?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*(?:a\.?m\.?|p\.?m\.?)?|(?:[01]?\d|2[0-3]):[0-5]\d)",
        low,
    )
    if m_before:
        raw_t = m_before.group(1).strip()
        if not re.search(r"am|pm|:", raw_t):
            raw_t += " pm"
        available_before = parse_time_to_24h(raw_t)

    max_budget: float | None = None
    m_budget = re.search(
        r"(?:max(?:imum)?\s+budget|budget|under|within|at\s+most|not\s+more\s+than)\s*(?:is|of|:)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d{1,2})?)",
        low,
    )
    if m_budget:
        max_budget = float(m_budget.group(1).replace(",", ""))
    else:
        money = _MONEY_RE.search(text)
        if money:
            max_budget = float((money.group(1) or money.group(2)).replace(",", ""))

    advance_allowed: bool | None = None
    if re.search(r"\b(no advance|don'?t want to pay (?:an )?advance|do not want to pay (?:an )?advance|without advance)\b", low):
        advance_allowed = False
    elif re.search(r"\badvance (?:is )?(?:ok|okay|fine|allowed)\b", low):
        advance_allowed = True

    return UserConstraints(
        preferred_day=preferred_day,
        alternative_days=alternative_days,
        available_after=available_after,
        available_before=available_before,
        max_budget=max_budget,
        currency="INR",
        advance_payment_allowed=advance_allowed,
    )
