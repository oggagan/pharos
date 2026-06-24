"""Conversation store (SQLite): transcripts + structured intake + AI wrap-up, for the admin dashboard.

One row per chat session. Upserted every turn so even abandoned chats appear; the AI wrap-up
(summary/insights/next steps/score/sentiment) is filled in on completion or on first admin view.
"""
import json
import os
import sqlite3
import time
from contextlib import closing

from app.config import settings

DB = settings.conversations_db


def _conn():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL;")
    return c


def init():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    with closing(_conn()) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS conversations (
            session_id TEXT PRIMARY KEY,
            created_at REAL, updated_at REAL,
            flow TEXT, mode TEXT, status TEXT, channel TEXT DEFAULT 'web',
            request_type TEXT, reference TEXT,
            name TEXT, dob TEXT, age INTEGER, phone TEXT, address TEXT, detail TEXT,
            escalated INTEGER DEFAULT 0, turns INTEGER DEFAULT 0,
            transcript TEXT, intake TEXT,
            summary TEXT, insights TEXT, next_steps TEXT, score INTEGER, sentiment TEXT,
            user_email TEXT DEFAULT '', admin_note TEXT DEFAULT '', admin_status TEXT DEFAULT 'new'
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS appointments (
            id TEXT PRIMARY KEY, created_at REAL, session_id TEXT, user_email TEXT DEFAULT '',
            kind TEXT, name TEXT, dob TEXT, phone TEXT, address TEXT, detail TEXT,
            slot TEXT, reference TEXT, status TEXT DEFAULT 'booked'
        )""")
        # migrate older DBs
        for col, ddl in [("user_email", "user_email TEXT DEFAULT ''"),
                         ("admin_note", "admin_note TEXT DEFAULT ''"),
                         ("admin_status", "admin_status TEXT DEFAULT 'new'")]:
            try:
                c.execute(f"ALTER TABLE conversations ADD COLUMN {ddl}")
            except sqlite3.OperationalError:
                pass
        c.commit()


init()


def upsert(session_id: str, *, flow="", mode="", status="active", channel="web",
           transcript=None, intake=None, escalated=False, user_email=""):
    now = time.time()
    intake = intake or {}
    tr = json.dumps(transcript or [])
    with closing(_conn()) as c:
        exists = c.execute("SELECT 1 FROM conversations WHERE session_id=?", (session_id,)).fetchone()
        fields = dict(
            updated_at=now, flow=flow, mode=mode, status=status, channel=channel,
            request_type=intake.get("request_type", ""), reference=intake.get("reference", ""),
            name=intake.get("full_name", ""), dob=intake.get("dob", ""),
            age=intake.get("age"), phone=intake.get("phone", ""),
            address=intake.get("address", ""), detail=intake.get("detail", ""),
            escalated=1 if escalated else 0, turns=len(transcript or []),
            transcript=tr, intake=json.dumps(intake), user_email=user_email or "",
        )
        if exists:
            sets = ", ".join(f"{k}=?" for k in fields)
            c.execute(f"UPDATE conversations SET {sets} WHERE session_id=?",
                      (*fields.values(), session_id))
        else:
            cols = ", ".join(["session_id", "created_at", *fields.keys()])
            ph = ", ".join(["?"] * (2 + len(fields)))
            c.execute(f"INSERT INTO conversations ({cols}) VALUES ({ph})",
                      (session_id, now, *fields.values()))
        c.commit()


def set_wrapup(session_id, *, summary, insights, next_steps, score, sentiment):
    with closing(_conn()) as c:
        c.execute("""UPDATE conversations SET summary=?, insights=?, next_steps=?, score=?, sentiment=?
                     WHERE session_id=?""",
                  (summary, json.dumps(insights), json.dumps(next_steps), score, sentiment, session_id))
        c.commit()


def _row(r):
    d = dict(r)
    d["transcript"] = json.loads(d.get("transcript") or "[]")
    d["intake"] = json.loads(d.get("intake") or "{}")
    d["insights"] = json.loads(d.get("insights") or "[]")
    d["next_steps"] = json.loads(d.get("next_steps") or "[]")
    return d


def get(session_id):
    with closing(_conn()) as c:
        r = c.execute("SELECT * FROM conversations WHERE session_id=?", (session_id,)).fetchone()
    return _row(r) if r else None


def list_recent(limit=200):
    with closing(_conn()) as c:
        rows = c.execute(
            """SELECT session_id, created_at, updated_at, flow, status, request_type, reference,
                      name, phone, score, sentiment, escalated, turns, summary, user_email,
                      admin_status, admin_note
               FROM conversations ORDER BY updated_at DESC LIMIT ?""", (limit,)).fetchall()
    return [dict(r) for r in rows]


def metrics():
    with closing(_conn()) as c:
        total = c.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
        completed = c.execute("SELECT COUNT(*) FROM conversations WHERE status='completed'").fetchone()[0]
        escalated = c.execute("SELECT COUNT(*) FROM conversations WHERE escalated=1").fetchone()[0]
        avg_score = c.execute("SELECT AVG(score) FROM conversations WHERE score IS NOT NULL").fetchone()[0]
        by_flow = c.execute(
            "SELECT COALESCE(NULLIF(request_type,''), COALESCE(NULLIF(flow,''),'chat')) k, COUNT(*) n "
            "FROM conversations GROUP BY k ORDER BY n DESC").fetchall()
        by_day = c.execute(
            "SELECT date(created_at,'unixepoch') d, COUNT(*) n FROM conversations "
            "GROUP BY d ORDER BY d DESC LIMIT 14").fetchall()
        by_sent = c.execute(
            "SELECT COALESCE(NULLIF(sentiment,''),'unknown') s, COUNT(*) n FROM conversations GROUP BY s").fetchall()
    return {
        "total": total, "completed": completed, "escalated": escalated,
        "completion_rate": round(100 * completed / total) if total else 0,
        "avg_score": round(avg_score) if avg_score else None,
        "by_flow": [dict(r) for r in by_flow],
        "by_day": [dict(r) for r in reversed(by_day)],
        "by_sentiment": [dict(r) for r in by_sent],
    }


def set_admin(session_id: str, note: str | None = None, status: str | None = None):
    sets, vals = [], []
    if note is not None:
        sets.append("admin_note=?"); vals.append(note)
    if status is not None:
        sets.append("admin_status=?"); vals.append(status)
    if not sets:
        return
    vals.append(session_id)
    with closing(_conn()) as c:
        c.execute(f"UPDATE conversations SET {', '.join(sets)} WHERE session_id=?", vals)
        c.commit()


def add_appointment(*, session_id, user_email, kind, name, dob, phone, address, detail, slot, reference):
    import time as _t
    with closing(_conn()) as c:
        c.execute("""INSERT OR REPLACE INTO appointments
            (id, created_at, session_id, user_email, kind, name, dob, phone, address, detail, slot, reference, status)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'booked')""",
                  (reference, _t.time(), session_id, user_email or "", kind, name, dob, phone,
                   address, detail, slot, reference))
        c.commit()


def list_appointments(limit=300):
    with closing(_conn()) as c:
        rows = c.execute("SELECT * FROM appointments ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def user_profile(email: str):
    """Most recent name + request count for a returning logged-in user (no fabrication)."""
    if not email:
        return None
    with closing(_conn()) as c:
        name = c.execute(
            "SELECT name FROM conversations WHERE user_email=? AND name!='' ORDER BY updated_at DESC LIMIT 1",
            (email,)).fetchone()
        cnt = c.execute(
            "SELECT COUNT(*) FROM conversations WHERE user_email=? AND reference!=''", (email,)).fetchone()[0]
    return {"name": name[0] if name else "", "requests": cnt}


def recap_for(email: str):
    """A short, factual recap of a returning user's history to seed a NEW conversation thread,
    so the assistant genuinely 'remembers' them across sessions. Returns None if we know nothing."""
    prof = user_profile(email)
    if not prof or not prof.get("name"):
        return None
    parts = [f"Returning patient on file: {prof['name']}."]
    with closing(_conn()) as c:
        ap = c.execute(
            "SELECT kind, slot, detail, reference FROM appointments WHERE user_email=? "
            "ORDER BY created_at DESC LIMIT 1", (email,)).fetchone()
        cv = c.execute(
            "SELECT summary FROM conversations WHERE user_email=? AND summary IS NOT NULL AND summary!='' "
            "ORDER BY updated_at DESC LIMIT 1", (email,)).fetchone()
    if ap:
        det = (ap["detail"] or "").strip()
        parts.append(f"Last booking: {ap['kind']} on {ap['slot']}"
                     + (f" for {det}" if det else "") + f" (ref {ap['reference']}).")
    if cv and cv["summary"]:
        parts.append(f"Last visit: {cv['summary']}")
    if prof.get("requests"):
        parts.append(f"{prof['requests']} request(s) on file in total.")
    recap = " ".join(parts)[:600]
    return ("(Background on this returning patient, for your context only. Do not recite it verbatim "
            "or re-introduce yourself; use it only if relevant.) " + recap)


def delete(session_id: str):
    """Remove a conversation and any appointments tied to it (admin housekeeping)."""
    with closing(_conn()) as c:
        c.execute("DELETE FROM conversations WHERE session_id=?", (session_id,))
        c.execute("DELETE FROM appointments WHERE session_id=?", (session_id,))
        c.commit()
