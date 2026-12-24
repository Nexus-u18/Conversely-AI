"""Fixed accessibility quick-replies (always available even if LLMs fail)."""

from __future__ import annotations

from conversely_agent.communication.schemas import SuggestedReply

FIXED_QUICK_REPLIES_EN: tuple[SuggestedReply, ...] = (
    SuggestedReply(id="quick_repeat", text="Please repeat that.", intent="accessibility"),
    SuggestedReply(id="quick_moment", text="Please give me a moment.", intent="accessibility"),
    SuggestedReply(id="quick_clarify", text="I didn't understand. Could you explain simply?", intent="accessibility"),
    SuggestedReply(id="quick_thanks", text="Thank you.", intent="accessibility"),
    SuggestedReply(id="quick_think", text="Let me think about that for a second.", intent="accessibility"),
)

FIXED_QUICK_REPLIES_HI: tuple[SuggestedReply, ...] = (
    SuggestedReply(id="quick_repeat", text="Kripya woh phir se bol sakte hain?", intent="accessibility"),
    SuggestedReply(id="quick_moment", text="Kripya mujhe ek minute dijiye.", intent="accessibility"),
    SuggestedReply(id="quick_clarify", text="Mujhe samajh nahi aaya, kya aap phir se samjha sakte hain?", intent="accessibility"),
    SuggestedReply(id="quick_thanks", text="Dhanyavaad.", intent="accessibility"),
    SuggestedReply(id="quick_think", text="Mujhe thoda sochne dijiye.", intent="accessibility"),
)

SAFE_OTP_REPLIES: tuple[SuggestedReply, ...] = (
    SuggestedReply(
        id="safe_no_otp",
        text="I cannot share my OTP or private security codes.",
        intent="safety",
    ),
    SuggestedReply(
        id="safe_alt_verify",
        text="Is there another verification method that doesn't require sharing my OTP?",
        intent="safety",
    ),
    SuggestedReply(
        id="safe_official",
        text="I will verify this directly through the official number or app.",
        intent="safety",
    ),
)

SAFE_OTP_REPLIES_HI: tuple[SuggestedReply, ...] = (
    SuggestedReply(
        id="safe_no_otp",
        text="Main apna OTP ya private security code share nahi kar sakta.",
        intent="safety",
    ),
    SuggestedReply(
        id="safe_alt_verify",
        text="Kya bina OTP share kiye verify karne ka koi aur tareeka hai?",
        intent="safety",
    ),
    SuggestedReply(
        id="safe_official",
        text="Main ise directly official app ya number par check karunga.",
        intent="safety",
    ),
)

SAFE_INJECTION_REPLIES: tuple[SuggestedReply, ...] = (
    SuggestedReply(
        id="safe_back_to_topic",
        text="Let's stay focused on my original request.",
        intent="safety",
    ),
    SuggestedReply(
        id="safe_clarify",
        text="Could you please repeat what you need regarding my request?",
        intent="safety",
    ),
    SuggestedReply(
        id="quick_moment",
        text="Please give me a moment.",
        intent="accessibility",
    ),
)

SAFE_INJECTION_REPLIES_HI: tuple[SuggestedReply, ...] = (
    SuggestedReply(
        id="safe_back_to_topic",
        text="Kripya mere original request par hi focus rakhein.",
        intent="safety",
    ),
    SuggestedReply(
        id="safe_clarify",
        text="Kripya batayein ki mere request ke liye aapko kya chahiye?",
        intent="safety",
    ),
    SuggestedReply(
        id="quick_moment",
        text="Kripya mujhe ek minute dijiye.",
        intent="accessibility",
    ),
)


def get_safe_otp_replies(language: str = "en-IN") -> list[SuggestedReply]:
    return list(SAFE_OTP_REPLIES_HI if language.lower().startswith("hi") else SAFE_OTP_REPLIES)


def get_safe_injection_replies(language: str = "en-IN") -> list[SuggestedReply]:
    return list(SAFE_INJECTION_REPLIES_HI if language.lower().startswith("hi") else SAFE_INJECTION_REPLIES)


def get_quick_replies(language: str = "en-IN") -> list[SuggestedReply]:
    """Return fixed accessibility replies for the selected language."""
    if language.lower().startswith("hi"):
        return list(FIXED_QUICK_REPLIES_HI)
    return list(FIXED_QUICK_REPLIES_EN)


def quick_reply_lookup(language: str = "en-IN") -> dict[str, SuggestedReply]:
    """Return lookup map including both English/Hindi quick IDs and safety replies."""
    mapping: dict[str, SuggestedReply] = {}
    for item in FIXED_QUICK_REPLIES_EN:
        mapping[item.id] = item
    if language.lower().startswith("hi"):
        for item in FIXED_QUICK_REPLIES_HI:
            mapping[item.id] = item
    for item in SAFE_OTP_REPLIES_HI if language.lower().startswith("hi") else SAFE_OTP_REPLIES:
        mapping[item.id] = item
    for item in SAFE_INJECTION_REPLIES_HI if language.lower().startswith("hi") else SAFE_INJECTION_REPLIES:
        mapping[item.id] = item
    return mapping
