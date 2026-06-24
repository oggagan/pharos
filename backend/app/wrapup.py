"""LLM wrap-up of a conversation: summary, insights, next steps, score, sentiment.

Used to power the admin dashboard. Defensive: any failure falls back to a deterministic summary.
"""
import json

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm_client import get_chat_model

PROMPT = (
    "You analyse chats from a UK pharmacy's assistant. Given the transcript and any captured "
    "request details, return ONLY a compact JSON object with these keys:\n"
    '  "summary": one or two sentences on what the patient wanted and the outcome.\n'
    '  "insights": array of 2-4 short bullet strings worth noting for staff.\n'
    '  "next_steps": array of 1-3 short actions for the pharmacy team.\n'
    '  "score": integer 0-100 for how well the request was captured/handled.\n'
    '  "sentiment": one of "positive", "neutral", "negative".\n'
    "Return only the JSON."
)


def _fallback(transcript, intake) -> dict:
    rt = intake.get("request_type") or "General enquiry"
    if intake.get("reference"):
        summary = f"{rt} recorded for {intake.get('full_name', 'a caller')} (ref {intake['reference']})."
        steps = [f"Contact the caller on {intake['phone']}"] if intake.get("phone") else ["Follow up with the caller"]
        score = 80
    else:
        summary = "Conversation with the pharmacy assistant."
        steps, score = [], 55
    return {"summary": summary, "insights": [], "next_steps": steps, "score": score, "sentiment": "neutral"}


async def generate(transcript, intake) -> dict:
    convo = "\n".join(f"{t.get('role')}: {t.get('content')}" for t in transcript)[:6000]
    details = json.dumps({k: intake.get(k) for k in
                          ("request_type", "full_name", "dob", "phone", "address", "detail", "reference")
                          if intake.get(k)})
    try:
        model = get_chat_model("chat")
        resp = await model.ainvoke([
            SystemMessage(content=PROMPT),
            HumanMessage(content=f"DETAILS: {details}\n\nTRANSCRIPT:\n{convo}"),
        ])
        txt = (resp.content or "").strip()
        txt = txt[txt.find("{"): txt.rfind("}") + 1]
        d = json.loads(txt)
        return {
            "summary": str(d.get("summary", ""))[:600] or _fallback(transcript, intake)["summary"],
            "insights": [str(x)[:160] for x in (d.get("insights") or [])][:5],
            "next_steps": [str(x)[:160] for x in (d.get("next_steps") or [])][:5],
            "score": max(0, min(100, int(d.get("score") or 0))),
            "sentiment": (str(d.get("sentiment") or "neutral").lower()
                          if str(d.get("sentiment", "")).lower() in ("positive", "neutral", "negative")
                          else "neutral"),
        }
    except Exception:
        return _fallback(transcript, intake)
