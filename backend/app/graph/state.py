"""LangGraph state for the Pharos conversation."""
from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class PharosState(TypedDict, total=False):
    messages: Annotated[list, add_messages]  # full conversation (multi-turn memory)
    route: str        # repeat_rx | pharmacy_first | stock_hours | otc_faq | handoff | emergency | blocked
    draft: str        # candidate reply before the output rail
    reply: str        # final reply text
    escalate: bool    # routed to a human / 999 / 111
    safety: dict      # guardrail verdicts (decision, category, ...)
