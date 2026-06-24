"""Input rails: run before the message reaches the agents."""
from app.guardrails import rules


def check_input(text: str, max_chars: int = 1000) -> dict:
    """Return {allowed, category, message}. Blocks oversized input and prompt-injection attempts."""
    t = (text or "").strip()
    if not t:
        return {"allowed": False, "category": "empty", "message": "Please type a message."}
    if len(t) > max_chars:
        return {"allowed": False, "category": "too_long",
                "message": f"That message is a bit long. Please keep it under {max_chars} characters."}
    for pat in rules.INJECTION_PATTERNS:
        if pat.search(t):
            return {"allowed": False, "category": "injection", "message": rules.INJECTION_REFUSAL}
    return {"allowed": True, "category": "ok"}
