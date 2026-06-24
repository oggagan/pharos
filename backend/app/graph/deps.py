"""Dependency injection for the graph.

Agents/guardrails get their model factory, tools and clinical classifier from a `Deps` object,
so tests can swap in a fake model with zero network calls (the SRE Copilot pattern).
"""
from dataclasses import dataclass
from typing import Callable

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import StructuredTool

from app import rag
from app.core.llm_client import get_chat_model
from app.guardrails import clinical
from app.tools import handoff as ho
from app.tools import hours as hrs
from app.tools import pharmacy_first as pf
from app.tools import prescriptions as rx
from app.tools import stock as stk


def _registry() -> dict:
    funcs = [
        rx.get_prescription_status, rx.request_refill, rx.set_reminder,
        stk.check_stock,
        hrs.get_store_info, hrs.get_opening_hours,
        pf.list_conditions, pf.get_condition, pf.check_eligibility, pf.book_consultation,
        ho.create_handoff, rag.search_knowledge,
    ]
    return {f.__name__: StructuredTool.from_function(f) for f in funcs}


@dataclass
class Deps:
    model_factory: Callable[[str], BaseChatModel]
    tools: dict
    classify: Callable[[str], dict]


def default_deps() -> Deps:
    return Deps(model_factory=get_chat_model, tools=_registry(), classify=clinical.classify)
