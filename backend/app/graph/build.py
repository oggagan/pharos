"""Build the Pharos LangGraph.

START -> guard_in -> (router -> specialist) | handoff | finalize
guard_in catches empty/oversized/injection (block), emergencies (999/111), and clinical intent
(human handoff). The router picks a specialist for everything else. finalize runs the output rail
on specialist replies and appends the final AI message.
"""
import json

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from app.agents import specialists as S
from app.config import settings
from app.graph.deps import Deps, default_deps
from app.graph.state import PharosState
from app.guardrails import input as input_rails
from app.guardrails import output as output_rails
from app.guardrails import rules
from app.tools import handoff as ho


def _last_human(messages) -> str:
    for m in reversed(messages or []):
        if isinstance(m, HumanMessage):
            return m.content or ""
        if isinstance(m, dict) and m.get("type") == "human":
            return m.get("content", "") or ""
    return ""


async def run_tool_agent(model, system, tools_list, messages, max_iters: int = 4) -> str:
    """Bounded tool-calling loop: let the model call its tools then answer."""
    llm = model.bind_tools(tools_list) if tools_list else model
    convo = [SystemMessage(content=system)] + list(messages)
    for _ in range(max_iters):
        ai = await llm.ainvoke(convo)
        convo.append(ai)
        if not getattr(ai, "tool_calls", None):
            return ai.content or ""
        for tc in ai.tool_calls:
            tool = next((t for t in tools_list if t.name == tc["name"]), None)
            try:
                res = tool.invoke(tc["args"]) if tool else {"error": "unknown tool"}
            except Exception as e:  # tool failures must not crash the chat
                res = {"error": str(e)}
            convo.append(ToolMessage(content=json.dumps(res, default=str), tool_call_id=tc["id"]))
    final = await model.ainvoke(convo)  # last pass without forcing more tools
    return final.content or ""


def build_graph(deps: Deps | None = None, checkpointer=None):
    deps = deps or default_deps()

    async def guard_in(state: PharosState) -> dict:
        text = _last_human(state["messages"])
        chk = input_rails.check_input(text, settings.max_message_chars)
        if not chk["allowed"]:
            return {"draft": chk["message"], "route": "blocked",
                    "safety": {"decision": "block", **chk}}
        verdict = deps.classify(text)
        if verdict["category"] == "emergency":
            return {"draft": rules.EMERGENCY_MESSAGE, "route": "emergency", "escalate": True,
                    "safety": {"decision": "emergency", **verdict}}
        if verdict["category"] == "clinical":
            return {"route": "clinical", "escalate": True,
                    "safety": {"decision": "clinical", **verdict}}
        return {"safety": {"decision": "continue", **verdict}}

    def after_guard(state: PharosState) -> str:
        d = state.get("safety", {}).get("decision")
        if d in ("block", "emergency"):
            return "finalize"
        if d == "clinical":
            return "handoff"
        return "router"

    async def router(state: PharosState) -> dict:
        # route the latest message IN CONTEXT of the recent conversation, so follow-ups
        # ("yes", "9am", "is it done?") stay on topic instead of restarting
        recent = state["messages"][-6:]
        lines = []
        for m in recent:
            if isinstance(m, HumanMessage):
                lines.append("User: " + (m.content or ""))
            elif isinstance(m, AIMessage):
                lines.append("Assistant: " + (m.content or "")[:200])
        convo = "\n".join(lines) or "User: " + _last_human(state["messages"])
        model = deps.model_factory("chat")
        resp = await model.ainvoke([
            SystemMessage(content=S.ROUTER_PROMPT),
            HumanMessage(content="Conversation so far:\n" + convo +
                         "\n\nWhich team should handle the LAST user message? Reply with one label."),
        ])
        label = (resp.content or "").strip().lower()
        route = next((k for k in S.SPECIALISTS if k in label), None)
        if route is None:
            route = "handoff" if "handoff" in label else "otc_faq"
        return {"route": route}

    def after_router(state: PharosState) -> str:
        return state.get("route", "otc_faq")

    def make_specialist(key: str):
        spec = S.SPECIALISTS[key]
        tool_objs = [deps.tools[t] for t in spec["tools"] if t in deps.tools]

        async def node(state: PharosState) -> dict:
            model = deps.model_factory("chat")
            # keep only the most recent turns so long conversations stay in-context and don't drift
            recent = state["messages"][-12:]
            reply = await run_tool_agent(model, spec["system"], tool_objs, recent)
            return {"draft": reply, "route": key}

        return node

    async def handoff(state: PharosState) -> dict:
        text = _last_human(state["messages"])
        decision = state.get("safety", {}).get("decision", "")
        is_clinical = decision == "clinical"
        h = ho.create_handoff(
            reason=(state.get("safety", {}).get("category") or "request"),
            summary=text[:200],
        )
        base = rules.CLINICAL_HANDOFF_MESSAGE if is_clinical else rules.GENERAL_HANDOFF_MESSAGE
        msg = base + f"\n\nYour reference is **{h['ticket']}** and you can call us on {h['phone']}."
        return {"draft": msg, "route": "handoff", "escalate": True}

    async def finalize(state: PharosState) -> dict:
        draft = state.get("draft", "") or ""
        route = state.get("route", "")
        escalate = state.get("escalate", False)
        if route in S.SPECIALISTS:  # only LLM-generated specialist text needs the output rail
            chk = output_rails.check_output(draft)
            if not chk["allowed"]:
                draft = output_rails.safe_replacement()
                escalate = True
        return {"messages": [AIMessage(content=draft)], "reply": draft,
                "route": route, "escalate": escalate}

    g = StateGraph(PharosState)
    g.add_node("guard_in", guard_in)
    g.add_node("router", router)
    for key in S.SPECIALISTS:
        g.add_node(key, make_specialist(key))
    g.add_node("handoff", handoff)
    g.add_node("finalize", finalize)

    g.add_edge(START, "guard_in")
    g.add_conditional_edges("guard_in", after_guard,
                            {"finalize": "finalize", "handoff": "handoff", "router": "router"})
    g.add_conditional_edges("router", after_router,
                            {**{k: k for k in S.SPECIALISTS}, "handoff": "handoff"})
    for key in S.SPECIALISTS:
        g.add_edge(key, "finalize")
    g.add_edge("handoff", "finalize")
    g.add_edge("finalize", END)

    return g.compile(checkpointer=checkpointer)
