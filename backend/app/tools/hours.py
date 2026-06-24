"""Store info + opening hours tools (synthetic data)."""
from app.tools._data import load


def get_store_info() -> dict:
    """Return the pharmacy address, phone, opening hours and services."""
    s = load("store")
    return {"ok": True, **s}


def get_opening_hours(day: str = "") -> dict:
    """Return opening hours, for a specific day if given (e.g. 'Saturday')."""
    s = load("store")
    hours = s["hours"]
    if day:
        d = day.strip().capitalize()
        if d in hours:
            return {"ok": True, "day": d, "hours": hours[d]}
        return {"ok": True, "day": day, "message": "I do not recognise that day.", "all_hours": hours}
    return {"ok": True, "all_hours": hours}
