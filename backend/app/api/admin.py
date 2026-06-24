"""Admin API: conversations, transcripts, AI summaries/insights and metrics. Token-secured."""
import csv
import hmac
import io

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import Response

from app import store, wrapup
from app.config import settings

router = APIRouter(prefix="/api/admin")


def _auth(authorization: str, key: str):
    token = authorization[7:] if authorization.startswith("Bearer ") else (key or "")
    if not settings.admin_token or not hmac.compare_digest(token, settings.admin_token):
        raise HTTPException(status_code=401, detail="Unauthorized")


@router.get("/metrics")
def metrics(authorization: str = Header(default=""), key: str = Query(default="")):
    _auth(authorization, key)
    return store.metrics()


@router.get("/conversations")
def conversations(authorization: str = Header(default=""), key: str = Query(default="")):
    _auth(authorization, key)
    return {"conversations": store.list_recent()}


@router.get("/appointments")
def appointments(authorization: str = Header(default=""), key: str = Query(default="")):
    _auth(authorization, key)
    return {"appointments": store.list_appointments()}


@router.post("/conversation/{sid}/update")
async def update_conversation(sid: str, request: Request,
                             authorization: str = Header(default=""), key: str = Query(default="")):
    _auth(authorization, key)
    body = await request.json()
    store.set_admin(sid, note=body.get("note"), status=body.get("status"))
    return {"ok": True}


@router.post("/conversation/{sid}/delete")
def delete_conversation(sid: str, authorization: str = Header(default=""), key: str = Query(default="")):
    _auth(authorization, key)
    store.delete(sid)
    return {"ok": True}


@router.get("/export.csv")
def export_csv(authorization: str = Header(default=""), key: str = Query(default=""),
               type: str = Query(default="conversations")):
    """Download conversations or appointments as CSV for the pharmacy's records."""
    _auth(authorization, key)
    if type == "appointments":
        rows = store.list_appointments(limit=5000)
        cols = ["created_at", "reference", "kind", "name", "dob", "phone", "address",
                "detail", "slot", "status", "user_email", "session_id"]
    else:
        rows = store.list_recent(limit=5000)
        cols = ["session_id", "created_at", "updated_at", "flow", "status", "request_type",
                "reference", "name", "phone", "user_email", "escalated", "turns", "score",
                "sentiment", "admin_status", "admin_note", "summary"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in cols})
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="pharos-{type}.csv"'})


@router.get("/conversation/{sid}")
async def conversation(sid: str, authorization: str = Header(default=""), key: str = Query(default="")):
    _auth(authorization, key)
    conv = store.get(sid)
    if not conv:
        raise HTTPException(status_code=404, detail="Not found")
    # lazy AI wrap-up if it has content but no summary yet (e.g. free-chat conversations)
    if not conv.get("summary") and len(conv.get("transcript", [])) >= 2:
        res = await wrapup.generate(conv["transcript"], conv["intake"])
        store.set_wrapup(sid, summary=res["summary"], insights=res["insights"],
                         next_steps=res["next_steps"], score=res["score"], sentiment=res["sentiment"])
        conv = store.get(sid)
    return conv
