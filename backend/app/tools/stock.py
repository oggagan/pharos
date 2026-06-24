"""Stock lookup tool (synthetic data)."""
from app.tools._data import load


def check_stock(item: str) -> dict:
    """Check whether an over-the-counter item is in stock. Fuzzy-matches the query."""
    data = load("stock")
    q = (item or "").strip().lower()
    if not q:
        return {"ok": False, "message": "Tell me which product you are looking for."}
    # exact key, then substring either direction
    rec = data.get(q)
    if not rec:
        for key, val in data.items():
            if q in key or key in q or q in val["name"].lower():
                rec = val
                break
    if not rec:
        return {
            "ok": True,
            "found": False,
            "query": item,
            "message": "I do not have that exact item listed. Pop in or call the branch and the team "
            "can check the shelf for you.",
        }
    out = {"ok": True, "found": True, "name": rec["name"], "in_stock": rec["in_stock"],
           "price": "£" + rec["price"]}
    if rec.get("note"):
        out["note"] = rec["note"]
    return out
