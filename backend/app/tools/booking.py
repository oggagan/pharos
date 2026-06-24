"""Appointment slot assignment (synthetic - no real calendar)."""
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
_TIMES = ["9:30am", "11:00am", "2:00pm", "3:30pm", "4:30pm"]


def assign_slot(preferred: str = "") -> str:
    """Pick a concrete slot from a free-text preference (best-effort, deterministic)."""
    p = (preferred or "").lower()
    day = next((d for d in _DAYS if d.lower() in p), "Tuesday")
    if "morning" in p:
        t = "9:30am"
    elif "afternoon" in p:
        t = "2:00pm"
    elif "evening" in p or "after work" in p:
        t = "4:30pm"
    else:
        t = next((tm for tm in _TIMES if tm[:-2] in p), "4:30pm")
    return f"{day} at {t}"
