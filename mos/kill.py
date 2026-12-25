"""Kill switch, global or per business. Easy to pull; releasing it needs an owner-signed action."""
from __future__ import annotations

from . import audit
from .core import MosError, iso
from .db import tx


def engage(ctx, scope: str, reason: str) -> int:
    if scope != "global":
        ctx.require_business(scope)
    with tx(ctx.db) as c:
        c.execute("INSERT OR REPLACE INTO kill VALUES(?,?,?)", (scope, reason, iso()))
        # Approved actions are revoked too. Only a policy.resume request survives.
        where, args = ("", ()) if scope == "global" else (" AND business_id=?", (scope,))
        cur = c.execute("UPDATE actions SET status='canceled', signature=NULL, updated_at=? "
                        "WHERE status IN ('pending','approved') AND type<>'policy.resume'" + where, (iso(), *args))
        c.execute("UPDATE tasks SET state='canceled', updated_at=? WHERE state IN ('awaiting_approval','approved')" + where, (iso(), *args))
        audit.log(c, "operator", "kill.engage", None if scope == "global" else scope, reason=reason, canceled=cur.rowcount)
        return cur.rowcount


def active(ctx, bid: str) -> str | None:
    r = ctx.db.execute("SELECT scope,reason FROM kill WHERE scope IN ('global',?)", (bid,)).fetchone()
    return f"{r['scope']}: {r['reason']}" if r else None


def check(ctx, bid: str):
    k = active(ctx, bid)
    if k:
        raise MosError(f"kill switch engaged ({k})")
