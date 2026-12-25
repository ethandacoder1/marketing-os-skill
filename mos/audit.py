"""Hash-chained, append-only audit log. Tamper-evident, not tamper-proof."""
from __future__ import annotations

from .core import canonical, iso, redact, sha
from .db import tx

GENESIS = "sha256:" + "0" * 64


def _hash(at, actor, bid, action, detail, prev) -> str:
    return sha(canonical([at, actor, bid, action, detail, prev]))


def head(db) -> str:
    r = db.execute("SELECT hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    return r["hash"] if r else GENESIS


def log(db, actor: str, action: str, bid: str | None = None, **detail) -> str:
    """Joins the caller's transaction, or opens its own."""
    if not db.in_transaction:
        with tx(db):
            return log(db, actor, action, bid, **detail)
    prev, at, d = head(db), iso(), redact(canonical(detail).decode())
    h = _hash(at, actor, bid, action, d, prev)
    db.execute("INSERT INTO audit_log(at,actor,business_id,action,detail,prev_hash,hash) VALUES(?,?,?,?,?,?,?)",
               (at, actor, bid, action, d, prev, h))
    return h


def verify(db) -> tuple[bool, str]:
    """Walk the chain, then check every head that an owner signature vouched for is still in it."""
    prev, n, seen = GENESIS, 0, {GENESIS}
    for r in db.execute("SELECT * FROM audit_log ORDER BY seq"):
        if r["prev_hash"] != prev or _hash(r["at"], r["actor"], r["business_id"], r["action"], r["detail"], prev) != r["hash"]:
            return False, f"chain broken at seq {r['seq']}"
        prev, n = r["hash"], n + 1
        seen.add(prev)
    import json
    for r in db.execute("SELECT id,manifest FROM actions"):
        if json.loads(r["manifest"])["audit_head"] not in seen:
            return False, f"log entry referenced by action {r['id']} is missing (truncated or rewritten)"
    return True, f"{n} entries, head {prev[:19]}"
