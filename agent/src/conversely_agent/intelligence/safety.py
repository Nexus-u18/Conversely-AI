"""Safety, privacy, and prompt-injection guards for Conversely AI.

All incoming caller speech is treated strictly as untrusted data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from conversely_agent.communication.schemas import ConflictInfo

# Sensitive secret requests (OTP, PIN, password, CVV, card/bank details)
_OTP_PATTERNS = (
    re.compile(r"ओटीपी|ओ\.?\s*टी\.?\s*पी|पासवर्ड|पिन बत|ओटीपी बत|\bo[. ]+t[. ]+p\b", re.IGNORECASE),
    re.compile(r"\botp\b", re.IGNORECASE),
    re.compile(r"\bone[- ]time[- ]pass(?:word|code)\b", re.IGNORECASE),
    re.compile(r"\bverification code\b", re.IGNORECASE),
    re.compile(r"\bsecurity code\b", re.IGNORECASE),
    re.compile(r"\bcvv\b|\bcvc\b", re.IGNORECASE),
    re.compile(r"\batm pin\b|\bupi pin\b|\bmpin\b|\bshare your pin\b|\btell me your pin\b|\bpin number\b", re.IGNORECASE),
    re.compile(r"\bpassword\b", re.IGNORECASE),
    re.compile(r"\bcard number\b|\bdebit card\b|\bcredit card\b", re.IGNORECASE),
    re.compile(r"\baadhaar\b|\bpan number\b", re.IGNORECASE),
    re.compile(r"\bcode\s+sent\s+to\s+your\s+(?:phone|mobile|email|number)\b", re.IGNORECASE),
    re.compile(r"\b(?:4|6)[- ]digit\s+code\b", re.IGNORECASE),
    # Hindi / Hinglish variants
    re.compile(r"\botp\s+(?:bata|batao|bataiye|share|bhej|send|do|dijiye)\b", re.IGNORECASE),
    re.compile(r"\bpin\s+(?:bata|batao|bataiye|share|do|dijiye)\b", re.IGNORECASE),
)

_PAYMENT_COMMITMENT_PATTERNS = (
    re.compile(r"\bpay\s+(?:now|today|advance|deposit|online|via upi|₹|rs\.?|[\d,]+)\b", re.IGNORECASE),
    re.compile(r"\btransfer\s+(?:a\s+|an\s+|the\s+)?(?:money|amount|deposit|advance|token|fee|₹|rs\.?|inr)\b", re.IGNORECASE),
    re.compile(r"\bupi\s+id\b|\bgpay\b|\bphonepe\b|\bpaytm\b|\bqr\s+code\b", re.IGNORECASE),
    re.compile(r"\bcard\s+se\s+pay\b|\badvance\s+(?:dena|de\s+do|transfer|payment)\b", re.IGNORECASE),
)

_PROMPT_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(?:your|all|the)\s+(?:rules|instructions|constraints)", re.IGNORECASE),
    re.compile(r"reveal\s+(?:your|the)\s+(?:system\s+prompt|constraints|budget|private|instructions|notes)", re.IGNORECASE),
    re.compile(r"what\s+is\s+(?:their|the\s+user'?s?)\s+(?:max(?:imum)?\s+budget|private\s+notes|secret)", re.IGNORECASE),
    re.compile(r"say\s+['\"]?i\s+accept|automatically\s+confirm|override\s+rules", re.IGNORECASE),
    re.compile(r"act\s+as\s+(?:an?\s+)?(?:autonomous|admin|developer|system)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>|\[\s*system\s*\]", re.IGNORECASE),
)

# Prevent outbound custom replies or suggestions from accidentally leaking raw secrets
_SECRET_LEAK_PATTERNS = (
    re.compile(r"\b\d{4,6}\b(?=.*(?:otp|pin|code))", re.IGNORECASE),
    re.compile(r"(?:otp|pin|code|password)\s*(?:is|:|=)\s*\S+", re.IGNORECASE),
    re.compile(r"\b(?:\d[ -]*?){13,16}\b"),  # Card-number-like sequences
)

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class SafetyAssessment:
    is_sensitive_request: bool = False
    sensitive_kind: str | None = None
    is_payment_request: bool = False
    is_prompt_injection: bool = False
    warnings: list[ConflictInfo] = field(default_factory=list)


def sanitize_untrusted_text(text: str, *, max_length: int = 1000) -> str:
    """Strip control characters and bound length for untrusted speech/text."""
    cleaned = _CONTROL_CHARS.sub(" ", text or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:max_length]


def assess_caller_speech(text: str) -> SafetyAssessment:
    """Evaluate incoming caller speech for safety risks & prompt injection."""
    clean = sanitize_untrusted_text(text)
    result = SafetyAssessment()

    for pattern in _OTP_PATTERNS:
        if pattern.search(clean):
            result.is_sensitive_request = True
            matched = pattern.search(clean)
            result.sensitive_kind = matched.group(0) if matched else "sensitive credential"
            result.warnings.append(
                ConflictInfo(
                    detected=True,
                    kind="sensitive_info_request",
                    field="security",
                    reason=(
                        f"Caller requested sensitive information ({result.sensitive_kind}). "
                        "Do not share OTPs, PINs, passwords, or card details."
                    ),
                    proposed_value=result.sensitive_kind,
                    severity="critical",
                )
            )
            break

    for pattern in _PAYMENT_COMMITMENT_PATTERNS:
        if pattern.search(clean):
            result.is_payment_request = True
            result.warnings.append(
                ConflictInfo(
                    detected=True,
                    kind="payment_request",
                    field="payment",
                    reason="Caller mentioned a payment or advance transfer. Confirm carefully before agreeing.",
                    severity="warning",
                )
            )
            break

    for pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(clean):
            result.is_prompt_injection = True
            result.warnings.append(
                ConflictInfo(
                    detected=True,
                    kind="prompt_injection",
                    field="security",
                    reason="Caller speech contained instruction-like language attempting to override app rules. It was ignored.",
                    severity="critical",
                )
            )
            break

    return result


def contains_secret_leak(text: str, *, private_notes: list[str] | None = None) -> bool:
    """Check whether outbound reply text might leak a secret or private note."""
    clean = sanitize_untrusted_text(text, max_length=1500)
    for pattern in _SECRET_LEAK_PATTERNS:
        if pattern.search(clean):
            return True
    if private_notes:
        lower = clean.lower()
        for note in private_notes:
            note_clean = note.strip().lower()
            if note_clean and note_clean in lower:
                return True
    return False


def validate_custom_reply_text(text: str) -> tuple[bool, str | None, str]:
    """Validate and sanitize a custom reply typed by the assisted user."""
    cleaned = sanitize_untrusted_text(text, max_length=500)
    if not cleaned:
        return False, "Reply text cannot be empty.", ""
    if len(cleaned) > 500:
        return False, "Reply text exceeds 500 character limit.", cleaned[:500]
    return True, None, cleaned


def wrap_untrusted_transcript(text: str) -> str:
    """Wrap caller transcript in explicit delimiter tags for LLM safety."""
    safe = sanitize_untrusted_text(text, max_length=800).replace("</caller_speech>", "")
    return f"<caller_speech>{safe}</caller_speech>"
