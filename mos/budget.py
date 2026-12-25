"""Budget ledger in integer micro-dollars. Reserve before spending; reconcile on receipt.

The cap is min(config, HARD_CEILING): editing config can lower it, never raise it above the ceiling."""
from __future__ import annotations

import datetime as dt
import uuid
from decimal import ROUND_CEILING, Decimal, InvalidOperation

from . import audit, kill
from .core import MosError, iso, now
from .db import tx

HARD_CEILING_USD = Decimal("25")
MICRO = Decimal(1_000_000)


def micro(v) -> int:
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise MosError(f"not an amount: {v!r}") from None
    if not d.is_finite() or d < 0:
        raise MosError(f"amount must be finite and non-negative: {v!r}")
    return int((d * MICRO).to_integral_value(ROUND_CEILING))


def usd(m: int) -> str:
    return f"${Decimal(m) / MICRO:.4f}"


def caps(ctx, bid: str) -> tuple[int, int]:
    g = min(micro(ctx.policy["budget"]["global_monthly_usd"]), micro(HARD_CEILING_USD))
    return g, min(micro(ctx.business_config(bid).get("monthly_budget_usd", 0)), g)


def month() -> str:
    return now().strftime("%Y-%m")


def committed(c, bid: str | None = None) -> int:
    """Open reservations count in every month until settled: an unknown bill is never forgotten."""
    q = ("SELECT COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_micro "
         "WHEN status='reconciled' AND month=? THEN actual_micro ELSE 0 END),0) FROM costs")
    return c.execute(q + (" WHERE business_id=?" if bid else ""), (month(), bid) if bid else (month(),)).fetchone()[0]


def quote(ctx, provider: str, sku: str, units) -> tuple[int, str, str]:
    """Maximum spend including the retry allowance. Unknown, disabled, unverified or stale prices are refused."""
    key = f"{provider}/{sku}"
    p = ctx.config("provider_prices.json")["prices"].get(key)
    if not p:
        raise MosError(f"no price on file for {key}; paid call refused")
    if not p.get("enabled"):
        raise MosError(f"{key} is not enabled; a new paid service needs owner approval")
    if not p.get("verified_at"):
        raise MosError(f"price for {key} was never verified against the official rate card")
    age = now().date() - dt.date.fromisoformat(p["verified_at"])
    if not dt.timedelta(0) <= age <= dt.timedelta(days=ctx.policy["budget"]["price_max_age_days"]):
        raise MosError(f"price for {key} is stale (verified {p['verified_at']})")
    if micro(units) == 0:
        raise MosError("units must be positive")
    total = Decimal(str(p["usd_per_unit"])) * Decimal(str(units)) * (1 + int(p.get("retry_allowance", 1)))
    return micro(total), p["kind"], p["verified_at"]


def reserve(ctx, bid: str, provider: str, sku: str, units, task_id: str | None = None) -> dict:
    from . import workspace
    kill.check(ctx, bid)
    workspace.require_approved_profile(ctx, bid)
    amount, kind, version = quote(ctx, provider, sku, units)
    g_cap, b_cap = caps(ctx, bid)
    t = ctx.policy["budget"]
    with tx(ctx.db) as c:
        for label, used, cap in (("global", committed(c), g_cap), ("workspace", committed(c, bid), b_cap)):
            if used + amount > cap:
                raise MosError(f"{label} budget: {usd(used)} committed + {usd(amount)} exceeds {usd(cap)}")
            if kind == "generation" and used * 100 >= cap * t["pause_generation_pct"]:
                raise MosError(f"{label} budget is past {t['pause_generation_pct']}%: paid generation is paused")
        rid = "r-" + uuid.uuid4().hex[:12]
        c.execute("INSERT INTO costs VALUES(?,?,?,?,?,?,?,NULL,'reserved',?,?,?)",
                  (rid, bid, task_id, provider, sku, kind, amount, version, month(), iso()))
        audit.log(c, "agent", "budget.reserve", bid, id=rid, micro=amount, provider=provider, sku=sku)
        alert = committed(c) * 100 >= g_cap * t["alert_pct"] or committed(c, bid) * 100 >= b_cap * t["alert_pct"]
    return {"reservation": rid, "max_usd": usd(amount), "alert": alert}


def _settle(ctx, bid, rid, status, actual, why):
    with tx(ctx.db) as c:
        r = c.execute("SELECT * FROM costs WHERE id=? AND business_id=?", (rid, bid)).fetchone()
        if not r:
            raise MosError(f"no reservation {rid} in {bid}")
        if r["status"] != "reserved":
            raise MosError(f"reservation {rid} already {r['status']}")
        c.execute("UPDATE costs SET status=?, actual_micro=?, month=? WHERE id=?", (status, actual, month(), rid))
        audit.log(c, "agent", f"budget.{status}", bid, id=rid, micro=actual, why=why,
                  overage=bool(actual and actual > r["reserved_micro"]))


def reconcile(ctx, bid, rid, actual_usd, receipt: str):
    if not receipt.strip():
        raise MosError("reconcile needs a receipt reference; without one the reservation stays held")
    _settle(ctx, bid, rid, "reconciled", micro(actual_usd), receipt)


def release(ctx, bid, rid, reason: str):
    if not reason.strip():
        raise MosError("release needs the reason the provider was never called")
    _settle(ctx, bid, rid, "released", None, reason)


def status(ctx, bid: str) -> dict:
    g, b = caps(ctx, bid)
    held = ctx.db.execute("SELECT COUNT(*) FROM costs WHERE status='reserved' AND business_id=?", (bid,)).fetchone()[0]
    return {"global": f"{usd(committed(ctx.db))} of {usd(g)}",
            "workspace": f"{usd(committed(ctx.db, bid))} of {usd(b)}", "open_reservations": held}
