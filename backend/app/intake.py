"""Deterministic guided-intake state machine (no LLM, fully testable).

Collects fields in order, parses + confirms the date of birth, validates the phone, and returns
the next prompt each turn. On the last step it returns done=True with the collected data.
"""
import re
import uuid
from datetime import date, datetime

from app.config import settings
from app.flows import FLOWS

_DOB_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %B %Y", "%d %b %Y", "%Y-%m-%d")


def parse_dob(s: str):
    s = (s or "").strip()
    for fmt in _DOB_FORMATS:
        try:
            d = datetime.strptime(s, fmt).date()
            if date(1900, 1, 1) <= d <= date.today():
                return d
        except ValueError:
            pass
    return None


def age_from(d: date) -> int:
    t = date.today()
    return t.year - d.year - ((t.month, t.day) < (d.month, d.day))


def _yes(s: str) -> bool:
    return bool(re.search(r"\b(yes|yep|yeah|correct|right|y|that'?s right|confirm)\b", s, re.I))


def _no(s: str) -> bool:
    return bool(re.search(r"\b(no|nope|wrong|incorrect|n)\b", s, re.I))


def _valid_phone(s: str) -> bool:
    return 9 <= len(re.sub(r"\D", "", s or "")) <= 15


def first_name(data: dict) -> str:
    return (data.get("full_name", "") or "there").split()[0]


def new_state(flow_id: str) -> dict:
    return {"flow": flow_id, "step": 0, "data": {}}


def prompt(state: dict) -> str:
    """The question for the current step."""
    flow = FLOWS[state["flow"]]
    steps = flow["steps"]
    key = steps[state["step"]]
    data = state["data"]
    if key == "full_name":
        return "May I take your full name, please?"
    if key == "dob":
        return f"Thanks {first_name(data)}. What's your date of birth? You can type it as DD/MM/YYYY."
    if key == "dob_confirm":
        d = data.get("_dob_date")
        pretty = d.strftime("%d %B %Y") if d else data.get("dob", "")
        return f"Just to confirm, your date of birth is {pretty} - is that right? (yes/no)"
    if key == "phone":
        return "What's the best phone number to reach you on?"
    if key == "address":
        return "And your address, including postcode?"
    if key == "detail":
        return flow["detail_prompt"]
    if key == "preferred_time":
        return flow["time_prompt"]
    return ""


def advance(state: dict, text: str) -> dict:
    """Apply the user's answer to the current step. Returns {reply, done, data}.

    If validation fails the step does not advance and reply re-asks.
    """
    flow = FLOWS[state["flow"]]
    steps = flow["steps"]
    key = steps[state["step"]]
    data = state["data"]
    text = (text or "").strip()

    if key == "full_name":
        if len(text) < 2:
            return {"reply": "Please tell me your full name.", "done": False, "data": data}
        data["full_name"] = text[:120]

    elif key == "dob":
        d = parse_dob(text)
        if not d:
            return {"reply": "I couldn't read that date. Please use DD/MM/YYYY, for example 05/09/1985.",
                    "done": False, "data": data}
        data["_dob_date"] = d
        data["dob"] = d.strftime("%d/%m/%Y")
        data["age"] = age_from(d)

    elif key == "dob_confirm":
        if _yes(text):
            pass  # confirmed, advance
        elif _no(text):
            state["step"] = steps.index("dob")  # go back and re-ask the DOB
            return {"reply": "No problem - what's your correct date of birth? (DD/MM/YYYY)",
                    "done": False, "data": data}
        else:
            return {"reply": "Sorry, is that date of birth correct? Please reply yes or no.",
                    "done": False, "data": data}

    elif key == "phone":
        if not _valid_phone(text):
            return {"reply": "That doesn't look like a valid phone number. Please include the full number.",
                    "done": False, "data": data}
        data["phone"] = re.sub(r"[^\d+ ]", "", text)[:24]

    elif key == "address":
        if len(text) < 5:
            return {"reply": "Please give your address including postcode.", "done": False, "data": data}
        data["address"] = text[:200]

    elif key == "detail":
        data["detail"] = text[:500]

    elif key == "preferred_time":
        data["preferred_time"] = text[:120]

    # advance
    state["step"] += 1
    if state["step"] >= len(steps):
        data.pop("_dob_date", None)
        if FLOWS[state["flow"]].get("books"):
            from app.tools import booking
            data["slot"] = booking.assign_slot(data.get("preferred_time", ""))
        data["reference"] = "PHR-" + uuid.uuid4().hex[:6].upper()
        return {"reply": _summary(state["flow"], data), "done": True, "data": data}
    return {"reply": prompt(state), "done": False, "data": data}


def _summary(flow_id: str, data: dict) -> str:
    flow = FLOWS[flow_id]
    booked = bool(data.get("slot"))
    rt = flow["request_type"].lower()
    if booked:
        noun = rt.replace(" booking", "")
        head = f"All booked, {first_name(data)}! I've **booked your {noun}**. Here are the details:"
    else:
        req = rt if rt.endswith("request") else rt + " request"
        head = f"Thank you, {first_name(data)}. I've **recorded your {req}**. Here's what I have:"
    lines = [head, ""]
    lines.append(f"- **Name:** {data.get('full_name','')}")
    if data.get("dob"):
        lines.append(f"- **Date of birth:** {data['dob']} (age {data.get('age','?')})")
    if data.get("phone"):
        lines.append(f"- **Phone:** {data['phone']}")
    if data.get("address"):
        lines.append(f"- **Address:** {data['address']}")
    if data.get("detail"):
        lines.append(f"- **{'For' if booked else 'Request'}:** {data['detail']}")
    if booked:
        lines.append(f"- **Appointment:** {data['slot']}")
    elif data.get("preferred_time"):
        lines.append(f"- **Preferred time:** {data['preferred_time']}")
    lines.append("")
    if booked:
        lines.append(
            f"Your reference is **{data['reference']}**. We've got you down for **{data['slot']}** at "
            f"{settings.pharmacy_name}. If you need to change it, call us on {settings.pharmacy_phone}. "
            "Anything else I can help with?"
        )
    else:
        lines.append(
            f"Your reference is **{data['reference']}**. Someone from the {settings.pharmacy_name} team will "
            f"contact you on **{data.get('phone','your number')}**, usually within one working day. "
            "Is there anything else I can help with?"
        )
    return "\n".join(lines)
