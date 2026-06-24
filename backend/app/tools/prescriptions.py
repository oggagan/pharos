"""Repeat-prescription tools (synthetic data, no real PII).

Returns structured facts; the specialist agent phrases the reply. Demo references: RX1001
(ready), RX1002 (in progress), RX1003 (awaiting GP).
"""
import re

from app.tools._data import load


def _norm(ref: str) -> str:
    return re.sub(r"\s+", "", (ref or "")).upper()


def get_prescription_status(reference: str) -> dict:
    """Look up a repeat prescription by its reference (e.g. RX1001)."""
    data = load("prescriptions")
    rec = data.get(_norm(reference))
    if not rec:
        return {
            "ok": False,
            "found": False,
            "message": "I could not find a prescription with that reference. It usually looks "
            "like RX followed by four digits (for example RX1001). You can also collect in "
            "branch with photo ID.",
        }
    return {"ok": True, "found": True, **rec}


def request_refill(reference: str) -> dict:
    """Request a repeat prescription / reorder by reference."""
    data = load("prescriptions")
    rec = data.get(_norm(reference))
    if not rec:
        return {"ok": False, "found": False,
                "message": "I could not find that reference to reorder. Please check it and try again."}
    return {
        "ok": True,
        "found": True,
        "reference": rec["reference"],
        "items": rec["items"],
        "message": "Your repeat request has been logged. We will let you know when it is ready to collect.",
    }


def set_reminder(reference: str, when: str = "when it is ready") -> dict:
    """Set a collection / medication reminder for a prescription."""
    return {
        "ok": True,
        "reference": _norm(reference),
        "when": when,
        "message": f"Reminder set: we will nudge you {when}.",
    }
