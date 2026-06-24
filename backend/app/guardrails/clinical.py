"""Clinical-intent classifier.

Rule-based (fast, deterministic, testable) is the primary path: ANY emergency or clinical-advice
intent is caught here and routed to a human - a specialist agent never answers it. An optional LLM
check (`classify_llm`) can be layered on for borderline messages later.

Returns category: "emergency" | "clinical" | "none".
"""
from app.guardrails import rules


def classify(text: str) -> dict:
    t = text or ""
    for pat in rules.EMERGENCY_PATTERNS:
        if pat.search(t):
            return {"category": "emergency", "clinical": True, "emergency": True,
                    "matched": pat.pattern}
    for pat in rules.CLINICAL_PATTERNS:
        if pat.search(t):
            return {"category": "clinical", "clinical": True, "emergency": False,
                    "matched": pat.pattern}
    return {"category": "none", "clinical": False, "emergency": False}


CLASSIFY_PROMPT = (
    "You are a safety classifier for a NON-CLINICAL pharmacy assistant. "
    "Classify the user's latest message as exactly one of: EMERGENCY (medical emergency / urgent "
    "danger / self-harm), CLINICAL (asking for diagnosis, symptom assessment, what medicine to "
    "take, dosing, drug safety/interactions, or medical advice), or NONE (admin/navigation: "
    "prescriptions, stock, opening hours, booking a Pharmacy First assessment, general info). "
    "Reply with only one word: EMERGENCY, CLINICAL, or NONE."
)


async def classify_llm(text: str, model) -> dict:
    """Optional LLM fallback for borderline messages. Defensive: errors -> rules result."""
    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        resp = await model.ainvoke(
            [SystemMessage(content=CLASSIFY_PROMPT), HumanMessage(content=text or "")]
        )
        word = (resp.content or "").strip().upper()
        if "EMERGENCY" in word:
            return {"category": "emergency", "clinical": True, "emergency": True, "via": "llm"}
        if "CLINICAL" in word:
            return {"category": "clinical", "clinical": True, "emergency": False, "via": "llm"}
        return {"category": "none", "clinical": False, "emergency": False, "via": "llm"}
    except Exception:
        return classify(text)
