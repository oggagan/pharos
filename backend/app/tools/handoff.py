"""Human-handoff tool: hand the conversation to a pharmacist."""
import uuid

from app.config import settings


def create_handoff(reason: str, summary: str = "") -> dict:
    """Create a handoff to a pharmacist with a reason + short summary of the conversation."""
    ticket = "PH-" + uuid.uuid4().hex[:6].upper()
    return {
        "ok": True,
        "ticket": ticket,
        "reason": reason,
        "summary": summary,
        "phone": settings.pharmacy_phone,
        "message": (
            f"I am connecting you with a pharmacist at {settings.pharmacy_name}. "
            f"Your reference is {ticket}. For anything urgent you can call us on "
            f"{settings.pharmacy_phone}, or in an emergency call 999."
        ),
    }
