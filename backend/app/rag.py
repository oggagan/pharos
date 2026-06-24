"""Lightweight RAG over the pharmacy knowledge base (pure-python, no heavy deps).

Splits knowledge.md into chunks and retrieves the top matches by term-overlap scoring. Good enough
for a small policy/FAQ corpus; swap in pgvector + embeddings (as in the SRE Copilot) for scale.
"""
import re
from functools import lru_cache
from pathlib import Path

_KB = Path(__file__).resolve().parent / "tools" / "data" / "knowledge.md"
_STOP = set(
    "the a an of to and or is are for in on at it your you we our with that this can do does how "
    "what when where which i my me have has if".split()
)


@lru_cache(maxsize=1)
def _chunks() -> list:
    text = _KB.read_text(encoding="utf-8")
    raw = re.split(r"\n(?=#)", text)  # split on markdown headings
    return [c.strip() for c in raw if len(c.strip()) > 30]


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "s"):  # light plural/tense stemming so 'returns'~'return'
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _toks(s: str) -> list:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", (s or "").lower())
            if w not in _STOP and len(w) > 2]


def retrieve(query: str, k: int = 3) -> list:
    q = set(_toks(query))
    if not q:
        return []
    scored = []
    for ch in _chunks():
        ct = _toks(ch)
        if not ct:
            continue
        overlap = sum(1 for w in set(ct) if w in q)
        if overlap:
            scored.append((overlap / (len(set(ct)) ** 0.35), ch))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:k]]


def search_knowledge(query: str) -> dict:
    """Search the pharmacy's policies, services, opening hours and FAQ to answer a question."""
    hits = retrieve(query, 3)
    if not hits:
        return {"ok": True, "found": False,
                "message": "I do not have that in our information - offer to connect a pharmacist or share the phone number."}
    return {"ok": True, "found": True, "passages": hits}
