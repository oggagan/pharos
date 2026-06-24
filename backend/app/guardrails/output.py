"""Output rails: validate the assistant's reply before it reaches the user.

Catches any medical advice / diagnosis / dosing that slipped through, and swaps it for a safe
escalation. Also appends the non-affiliation disclaimer where useful.
"""
from app.guardrails import rules


def check_output(text: str) -> dict:
    """Return {allowed, category, matched}. allowed=False means the reply must be replaced."""
    t = text or ""
    for pat in rules.BANNED_OUTPUT_PATTERNS:
        if pat.search(t):
            return {"allowed": False, "category": "medical_advice", "matched": pat.pattern}
    return {"allowed": True, "category": "ok"}


def safe_replacement() -> str:
    """Reply to use when the output rail blocks a generation."""
    return rules.CLINICAL_HANDOFF_MESSAGE
