"""Chat API: menu-driven flows + guided intake + free chat, streamed over SSE.

Request body: {session_id, action?, value?, message?}
  action="start"            -> greeting + main menu
  action="select", value=id -> start that flow (intake | info | chat)
  message="..."             -> a user turn (intake answer, or free-chat message)

SSE events: start -> [menu {options}] -> meta {route,escalate,flow} -> token* -> done | error
Every turn is recorded to the conversation store; completed intakes trigger an async AI wrap-up.
"""
import asyncio
import json
import re
from contextlib import contextmanager

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, SystemMessage

from app import auth, flows, intake, store, wrapup
from app.config import settings
from app.core.cost import summarize_cost
from app.guardrails import clinical, ratelimit, rules
from app.guardrails.ratelimit import cost_cap

try:
    from langchain_core.callbacks import get_usage_metadata_callback
except Exception:
    @contextmanager
    def get_usage_metadata_callback():
        class _N:
            usage_metadata: dict = {}
        yield _N()

router = APIRouter(prefix="/api")

# in-memory per-session flow state (uvicorn single process; persisted to the store each turn)
SESSIONS: dict = {}

_BOOK_RE = re.compile(
    r"\b(book|make|schedule|arrange|set ?up|i'?d like|i want|can i (get|have|book))\b[^.?!\n]{0,40}"
    r"\b(appointment|appt|consultation|vaccinat|vaccine|jab|booster)\b", re.I)
_VACC_RE = re.compile(r"\b(vaccin|vaccine|\bjab\b|flu|covid|booster)\b", re.I)
_AFFIRM_RE = re.compile(
    r"^(yes|yep|yeah|yup|sure|ok|okay|go ahead|please do|please|do it|book it|"
    r"sounds good|that works|let'?s do it|i would|i'?d like that)"
    r"(,?\s+(please|thanks|thank you|do it))?[.! ]*$", re.I)


def _booking_intent(text: str):
    """Detect a clear intent to book, so free chat hands off to the real booking flow."""
    if _BOOK_RE.search(text or ""):
        return "book_vaccination" if _VACC_RE.search(text or "") else "book_appointment"
    return None


def _last_assistant(s: dict) -> str:
    for t in reversed(s.get("transcript", [])):
        if t.get("role") == "assistant":
            return t.get("content", "") or ""
    return ""


def _affirmed_booking(s: dict, message: str):
    """A bare 'yes' right after the bot offered to book should start the real booking flow."""
    if not _AFFIRM_RE.match((message or "").strip()):
        return None
    la = _last_assistant(s).lower()
    booky = any(w in la for w in ("book", "appointment", "vaccinat", "jab", "consultation"))
    if "?" in la and booky:  # the assistant actually asked a booking question
        return "book_vaccination" if _VACC_RE.search(la) else "book_appointment"
    return None


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _ip(req: Request) -> str:
    xff = req.headers.get("x-forwarded-for", "")
    return xff.split(",")[0].strip() if xff else (req.client.host if req.client else "anon")


def _sess(sid: str) -> dict:
    if sid not in SESSIONS:
        base = {"mode": "menu", "flow": "", "intake": None, "transcript": [], "escalated": False}
        try:  # after a restart, rehydrate the transcript so the admin view is not truncated
            prior = store.get(sid)
            if prior:
                base["transcript"] = prior.get("transcript") or []
                base["escalated"] = bool(prior.get("escalated"))
        except Exception:
            pass
        SESSIONS[sid] = base
    return SESSIONS[sid]


def _rec(s: dict, role: str, content: str):
    s["transcript"].append({"role": role, "content": content})


def _persist(sid: str, s: dict, status: str):
    data = dict(s["intake"]["data"]) if s.get("intake") else {}
    if s.get("flow") in flows.FLOWS:
        data["request_type"] = flows.FLOWS[s["flow"]]["request_type"]
    if s.get("last_data"):
        data = s["last_data"]
    store.upsert(sid, flow=s.get("flow", ""), mode=s.get("mode", ""), status=status,
                 transcript=s["transcript"], intake=data, escalated=s.get("escalated", False),
                 user_email=(s.get("user") or {}).get("email", ""))


async def _stream_text(text: str):
    for i, w in enumerate(text.split(" ")):
        yield _sse("token", {"text": w if i == 0 else " " + w})
        await asyncio.sleep(0.008)


async def _wrapup_task(sid: str, transcript: list, intake_data: dict):
    res = await wrapup.generate(transcript, intake_data)
    store.set_wrapup(sid, summary=res["summary"], insights=res["insights"],
                     next_steps=res["next_steps"], score=res["score"], sentiment=res["sentiment"])


@router.get("/config")
async def config():
    """Public client config for the frontend (Cognito client id is public, not a secret)."""
    return {"cognito_region": settings.cognito_region,
            "cognito_client_id": settings.cognito_client_id,
            "free_message_limit": settings.free_message_limit}


@router.post("/chat")
async def chat(request: Request):
    body = await request.json()
    sid = (body.get("session_id") or "anon").strip()[:64] or "anon"
    action = body.get("action") or ""
    value = body.get("value") or ""
    message = (body.get("message") or "").strip()
    ip = _ip(request)
    graph = request.app.state.graph
    s = _sess(sid)

    # optional logged-in user (Cognito id token)
    ah = request.headers.get("authorization", "")
    if ah[:7].lower() == "bearer ":
        u = auth.verify(ah[7:])
        if u:
            s["user"] = u

    async def gen():
        yield _sse("start", {"session_id": sid})

        # --- start: greeting + menu ---
        if action == "start":
            user = s.get("user")
            SESSIONS[sid] = s2 = {"mode": "menu", "flow": "", "intake": None, "transcript": [],
                                  "escalated": False, "user": user}
            greet = flows.GREETING.format(pharmacy=settings.pharmacy_name)
            if user and user.get("email"):
                prof = store.user_profile(user["email"])
                if prof and prof.get("name"):  # only personalise if we genuinely know them
                    first = prof["name"].split()[0]
                    extra = (f" Good to see you again - you have {prof['requests']} request(s) on file."
                             if prof.get("requests") else " Welcome back.")
                    greet = f"Welcome back, {first}!{extra} How can I help today?"
                    # seed this fresh thread with their history so the bot truly remembers them
                    s2["pending_recap"] = store.recap_for(user["email"])
            _rec(s2, "assistant", greet)
            yield _sse("meta", {"route": "menu", "escalate": False, "flow": ""})
            async for ev in _stream_text(greet):
                yield ev
            yield _sse("menu", {"options": flows.MENU})
            _persist(sid, s2, "active")
            yield _sse("done", {"route": "menu", "escalate": False})
            return

        # generous per-session turn limit (not per-IP, so shared networks aren't throttled together)
        ok, limit_msg = ratelimit.allow_turn(sid)
        if not ok:
            yield _sse("error", {"message": limit_msg})
            return

        # --- menu selection ---
        if action == "select":
            item = next((m for m in flows.MENU if m["id"] == value), None)
            if not item:
                yield _sse("error", {"message": "Unknown option."})
                return
            _rec(s, "user", f"[{item['label']}]")
            if item["kind"] == "intake":
                s.update(mode="intake", flow=value, intake=intake.new_state(value))
                q = intake.prompt(s["intake"])
                _rec(s, "assistant", q)
                yield _sse("meta", {"route": "intake", "escalate": False, "flow": value})
                async for ev in _stream_text(q):
                    yield ev
                _persist(sid, s, "active")
                yield _sse("done", {"route": "intake", "escalate": False})
                return
            if item["kind"] == "info":
                s.update(mode="freechat", flow=value)
                async for ev in _run_llm(graph, sid, s, flows.INFO_QUERY.get(value, item["label"]), ip):
                    yield ev
                return
            # chat / something else
            s.update(mode="freechat", flow="other")
            msg = "Of course - ask me anything about the pharmacy, or type 'menu' to see the options again."
            _rec(s, "assistant", msg)
            yield _sse("meta", {"route": "chat", "escalate": False, "flow": "other"})
            async for ev in _stream_text(msg):
                yield ev
            _persist(sid, s, "active")
            yield _sse("done", {"route": "chat", "escalate": False})
            return

        # --- a typed message ---
        if not message:
            yield _sse("error", {"message": "Please type a message."})
            return
        if len(message) > settings.max_message_chars:
            yield _sse("error", {"message": "That message is a bit long, please shorten it."})
            return
        _rec(s, "user", message)

        if message.lower() in ("menu", "main menu", "start over", "options", "cancel", "back to menu", "go back"):
            s.update(mode="menu", flow="", intake=None)
            yield _sse("meta", {"route": "menu", "escalate": False, "flow": ""})
            yield _sse("menu", {"options": flows.MENU})
            _persist(sid, s, "active")
            yield _sse("done", {"route": "menu", "escalate": False})
            return

        # safety net: an emergency at ANY point (including mid-booking intake, which is otherwise
        # deterministic and never sees the graph's guardrail) -> 999/111 immediately, no silent booking
        if clinical.classify(message).get("category") == "emergency":
            s["escalated"] = True
            _rec(s, "assistant", rules.EMERGENCY_MESSAGE)
            yield _sse("meta", {"route": "emergency", "escalate": True, "flow": s.get("flow", "")})
            async for ev in _stream_text(rules.EMERGENCY_MESSAGE):
                yield ev
            _persist(sid, s, "active")
            yield _sse("done", {"route": "emergency", "escalate": True})
            return

        if s.get("mode") == "intake" and s.get("intake"):
            r = intake.advance(s["intake"], message)
            _rec(s, "assistant", r["reply"])
            yield _sse("meta", {"route": "intake", "escalate": False, "flow": s["flow"]})
            async for ev in _stream_text(r["reply"]):
                yield ev
            if r["done"]:
                flow_id = s["flow"]
                data = dict(r["data"]); data["request_type"] = flows.FLOWS[flow_id]["request_type"]
                s["last_data"] = data
                _persist(sid, s, "completed")
                if flows.FLOWS[flow_id].get("books"):  # actually create the appointment
                    store.add_appointment(
                        session_id=sid, user_email=(s.get("user") or {}).get("email", ""),
                        kind=flows.FLOWS[flow_id].get("kind", "appointment"),
                        name=data.get("full_name", ""), dob=data.get("dob", ""),
                        phone=data.get("phone", ""), address=data.get("address", ""),
                        detail=data.get("detail", ""), slot=data.get("slot", ""),
                        reference=data.get("reference", ""))
                asyncio.create_task(_wrapup_task(sid, list(s["transcript"]), data))
                s.update(mode="menu", flow="", intake=None)
                yield _sse("menu", {"options": flows.MENU})
            else:
                _persist(sid, s, "active")
            yield _sse("done", {"route": "intake", "escalate": False})
            return

        # if they clearly want to book, start the real booking flow (which actually books)
        bflow = _booking_intent(message) or _affirmed_booking(s, message)
        if bflow:
            s.update(mode="intake", flow=bflow, intake=intake.new_state(bflow))
            q = "Of course, I can book that for you now. " + intake.prompt(s["intake"])
            _rec(s, "assistant", q)
            yield _sse("meta", {"route": "intake", "escalate": False, "flow": bflow})
            async for ev in _stream_text(q):
                yield ev
            _persist(sid, s, "active")
            yield _sse("done", {"route": "intake", "escalate": False})
            return

        # free chat -> LLM graph
        async for ev in _run_llm(graph, sid, s, message, ip):
            yield ev

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _run_llm(graph, sid, s, message, ip):
    ok, msg = ratelimit.allow_llm(sid)
    if not ok:
        yield _sse("error", {"message": msg})
        return
    msgs = []
    recap = s.pop("pending_recap", None)  # returning-user context, injected once per new thread
    if recap:
        msgs.append(SystemMessage(content=recap))
    msgs.append(HumanMessage(content=message))
    try:
        with get_usage_metadata_callback() as cb:
            out = await graph.ainvoke({"messages": msgs},
                                      {"configurable": {"thread_id": sid}})
            usage = dict(getattr(cb, "usage_metadata", {}) or {})
    except Exception:
        yield _sse("error", {"message": "Sorry, something went wrong. Please try again."})
        return
    reply = out.get("reply", "") or ""
    route = out.get("route", ""); escalate = bool(out.get("escalate", False))
    s["escalated"] = s.get("escalated", False) or escalate
    _rec(s, "assistant", reply)
    yield _sse("meta", {"route": route, "escalate": escalate, "flow": s.get("flow", "")})
    async for ev in _stream_text(reply):
        yield ev
    cost = summarize_cost(usage)
    cost_cap.add(cost.get("usd", 0.0))
    _persist(sid, s, "active")
    yield _sse("done", {"route": route, "escalate": escalate})
