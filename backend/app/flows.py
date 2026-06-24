"""Menu + guided-intake flow definitions (NINA-style).

The main menu drives the conversation. Most options start a deterministic INTAKE flow that
collects the caller's details (name, DOB with confirmation, phone, address) plus a request-specific
detail, then records the request and tells them the team will be in touch. Info options route to the
LLM agents; "Something else" is free chat.
"""

# Main menu shown at the start and after a request is recorded.
MENU = [
    {"id": "book_appointment", "label": "Book an appointment", "kind": "intake"},
    {"id": "book_vaccination", "label": "Book a vaccination", "kind": "intake"},
    {"id": "repeat_prescription", "label": "Repeat prescription", "kind": "intake"},
    {"id": "callback", "label": "Request a call back", "kind": "intake"},
    {"id": "hours_stock", "label": "Opening hours & stock", "kind": "info"},
    {"id": "pharmacy_first", "label": "NHS Pharmacy First", "kind": "info"},
    {"id": "other", "label": "Something else", "kind": "chat"},
]

# Info options -> a question handed to the LLM agents.
INFO_QUERY = {
    "hours_stock": "What are your opening hours, address and services?",
    "pharmacy_first": "What is NHS Pharmacy First and who is it for?",
}

# Intake flows. `steps` are field keys collected in order. `detail`/`time` prompts are per flow.
FLOWS = {
    "book_appointment": {
        "request_type": "Appointment booking", "books": True, "kind": "appointment",
        "steps": ["full_name", "dob", "dob_confirm", "phone", "address", "detail", "preferred_time"],
        "detail_prompt": "What would you like the appointment for? (for example a blood pressure check, medication review, or travel advice)",
        "time_prompt": "When would suit you? (a day and rough time is fine)",
    },
    "book_vaccination": {
        "request_type": "Vaccination booking", "books": True, "kind": "vaccination",
        "steps": ["full_name", "dob", "dob_confirm", "phone", "address", "detail", "preferred_time"],
        "detail_prompt": "Which vaccination would you like? (for example flu, COVID-19, or travel)",
        "time_prompt": "When would suit you? (a day and rough time is fine)",
    },
    "repeat_prescription": {
        "request_type": "Repeat prescription",
        "steps": ["full_name", "dob", "dob_confirm", "phone", "address", "detail"],
        "detail_prompt": "Which medication(s) do you need? Please include the name and strength if you can.",
    },
    "callback": {
        "request_type": "Call back request",
        "steps": ["full_name", "dob", "dob_confirm", "phone", "address", "detail"],
        "detail_prompt": "What should we call you about? A short note is fine.",
    },
}

GREETING = (
    "Hi, I'm Pharos, the assistant for {pharmacy}. I can book appointments and vaccinations, "
    "sort repeat prescriptions, arrange a call back, or answer questions about the pharmacy. "
    "What would you like to do?"
)
