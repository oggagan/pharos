"""NHS Pharmacy First navigation tools (synthetic / factual, NON-clinical).

These explain the service and check the AGE BAND only (navigation). They never assess symptoms
or diagnose - anything clinical is escalated to the pharmacist by the guardrails.
"""
from app.tools._data import load


def list_conditions() -> dict:
    """List the seven NHS Pharmacy First conditions and their age criteria."""
    items = load("pharmacy_first")
    return {"ok": True, "conditions": [
        {"name": c["name"], "ages": c["ages"], "about": c["about"]} for c in items
    ]}


def _find(query: str):
    items = load("pharmacy_first")
    q = (query or "").strip().lower()
    for c in items:
        if q == c["key"] or q in c["name"].lower() or c["key"] in q or any(
            w in c["name"].lower() for w in q.split() if len(w) > 3
        ):
            return c
    return None


def get_condition(query: str) -> dict:
    """Explain one Pharmacy First condition (what it is, who it is for, what happens)."""
    c = _find(query)
    if not c:
        return {"ok": True, "found": False,
                "message": "That is not one of the seven Pharmacy First conditions. I can list them for you."}
    return {"ok": True, "found": True, "name": c["name"], "ages": c["ages"],
            "about": c["about"], "what": c["what"]}


def check_eligibility(condition: str, age: int | None = None) -> dict:
    """Navigation only: check whether an age falls in a condition's age band. Not a clinical assessment."""
    c = _find(condition)
    if not c:
        return {"ok": True, "found": False,
                "message": "I could not match that to a Pharmacy First condition."}
    note = "A pharmacist makes the final decision after speaking with you."
    if age is None:
        return {"ok": True, "found": True, "name": c["name"], "ages": c["ages"],
                "eligible": None, "message": f"This service is for {c['ages']}. {note}"}
    try:
        age = int(age)
    except (TypeError, ValueError):
        return {"ok": True, "found": True, "name": c["name"], "ages": c["ages"],
                "eligible": None, "message": f"This service is for {c['ages']}. {note}"}
    ok_age = age >= (c["min_age"] or 0) and (c["max_age"] is None or age <= c["max_age"])
    return {"ok": True, "found": True, "name": c["name"], "ages": c["ages"],
            "age": age, "in_age_band": ok_age, "note": note}


def book_consultation(condition: str) -> dict:
    """Offer a (demo) Pharmacy First consultation slot."""
    c = _find(condition)
    name = c["name"] if c else condition
    return {"ok": True, "condition": name,
            "slot": "today at 4:30pm (or the next available)",
            "message": f"I can hold a Pharmacy First consultation for {name}. A pharmacist will confirm and assess you in person."}
