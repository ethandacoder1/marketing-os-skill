"""Tests with the rules written down first. A result is only ever 'better', 'worse' or 'inconclusive', and most small tests are the last."""
from __future__ import annotations

import datetime as dt
import json
import math
import re

from . import audit
from .core import MosError, canonical, iso, now, parse_time
from .creative import CAMPAIGN
from .db import tx

NEED = {"hypothesis", "baseline", "audience", "variants", "primary_metric", "guardrails", "assignment_method", "minimum_days", "minimum_per_variant",
        "stopping_rule", "cost_usd", "confounders"}
RANDOM = "random"
METHODS = {RANDOM, "before_after", "alternating_posts"}


def needed(rate: float, lift: float) -> int:
    """People per variant to see a change from `rate` to `rate + lift`, 5% two-sided, 80% power."""
    a, b = rate, rate + lift
    if not (0 < a < 1 and 0 < b < 1 and lift):
        raise MosError("rates are between 0 and 1, and the change cannot be zero")
    m = (a + b) / 2
    return math.ceil((1.96 * math.sqrt(2 * m * (1 - m)) + 0.8416 * math.sqrt(a * (1 - a) + b * (1 - b))) ** 2 / lift ** 2)


def _get(ctx, bid: str, xid: str):
    r = ctx.db.execute("SELECT * FROM experiments WHERE business_id=? AND id=?", (bid, xid)).fetchone()
    if not r:
        raise MosError(f"no experiment {xid} in {bid}")
    return r


def _same(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def new(ctx, bid: str, xid: str, p: dict) -> dict:
    ctx.require_business(bid)
    if not CAMPAIGN.fullmatch(xid):
        raise MosError(f"invalid experiment id {xid!r}")
    gap = [k for k in sorted(NEED) if p.get(k) in (None, "", [], {})]
    if gap:
        raise MosError(f"write these down before starting: {', '.join(gap)}")
    if p["assignment_method"] not in METHODS:
        raise MosError(f"assignment_method is one of {', '.join(sorted(METHODS))}")
    if not isinstance(p["variants"], list) or len(p["variants"]) != 2 or len(set(p["variants"])) != 2:
        raise MosError("compare exactly two variants, the current one first")
    if not isinstance(p["primary_metric"], str):
        raise MosError("one primary metric; the rest are guardrails")
    if any(isinstance(p[k], bool) or not isinstance(p[k], int) or p[k] < low for k, low in (("minimum_days", 7), ("minimum_per_variant", 100))):
        raise MosError("run at least 7 whole days and 100 people per variant")
    for r in ctx.db.execute("SELECT id,plan FROM experiments WHERE business_id=? AND status='decided'", (bid,)):
        if _same(json.loads(r["plan"])["hypothesis"]) == _same(p["hypothesis"]) and not p.get("repeat_reason"):
            raise MosError(f"{r['id']} already tested this; read its result, or give a repeat_reason")
    size = needed(p["baseline_rate"], p["smallest_change"]) if p.get("baseline_rate") and p.get("smallest_change") else None
    with tx(ctx.db) as c:
        if c.execute("SELECT 1 FROM experiments WHERE business_id=? AND id=?", (bid, xid)).fetchone():
            raise MosError(f"experiment {xid} exists already")
        c.execute("INSERT INTO experiments VALUES(?,?,'planned',?,NULL,NULL,?)", (bid, xid, canonical(p).decode(), iso()))
        audit.log(c, "agent", "experiment.new", bid, id=xid)
    return {"experiment": xid, "status": "planned", "people_needed_per_variant": size,
            "note": f"{size} people per variant are needed; with fewer visitors, expect 'inconclusive'" if size and size > p["minimum_per_variant"] else None}


def start(ctx, bid: str, xid: str, at: str | None = None) -> dict:
    """Records that the owner's change went live. Changing a live site stays the owner's step."""
    when = parse_time(at) if at else now()
    if when > now() + dt.timedelta(minutes=5):
        raise MosError("start time is in the future")
    _get(ctx, bid, xid)
    with tx(ctx.db) as c:
        if not c.execute("UPDATE experiments SET status='running', started_at=? WHERE business_id=? AND id=? AND status='planned'", (iso(when), bid, xid)).rowcount:
            raise MosError(f"{xid} is not waiting to start")
        audit.log(c, "operator", "experiment.start", bid, id=xid)
    return {"experiment": xid, "status": "running"}


def judge(p: dict, counts: dict, days: float) -> dict:
    a, b = (counts[v] for v in p["variants"])
    ra, rb, lift = a["converted"] / a["people"], b["converted"] / b["people"], b["converted"] / b["people"] - a["converted"] / a["people"]
    margin = 1.96 * math.sqrt(ra * (1 - ra) / a["people"] + rb * (1 - rb) / b["people"])
    pool = (a["converted"] + b["converted"]) / (a["people"] + b["people"])
    se = math.sqrt(pool * (1 - pool) * (1 / a["people"] + 1 / b["people"]))
    pv = math.erfc(abs(lift) / se / math.sqrt(2)) if se else 1.0
    why = []
    if days < p["minimum_days"]:
        why.append(f"ran {days:.1f} of {p['minimum_days']} days")
    low = min(a["people"], b["people"])
    if low < p["minimum_per_variant"]:
        why.append(f"{low} of {p['minimum_per_variant']} people in the smaller group")
    if min(x["converted"] for x in (a, b)) < 5 or min(x["people"] - x["converted"] for x in (a, b)) < 5:
        why.append("too few conversions to judge")
    if p["assignment_method"] != RANDOM:
        why.append("people were not assigned at random, so other causes cannot be ruled out")
    if pv >= 0.05:
        why.append("the difference could easily be chance")
    share = a["people"] / (a["people"] + b["people"])
    if p["assignment_method"] == RANDOM and abs(share - 0.5) > 4 * math.sqrt(0.25 / (a["people"] + b["people"])):
        why.append("the groups are very different sizes, which suggests the split is broken")
    return {"verdict": "inconclusive" if why else "better" if lift > 0 else "worse", "why": why, "rates": {p["variants"][0]: round(ra, 4), p["variants"][1]: round(rb, 4)},
            "change": round(lift, 4), "range": [round(lift - margin, 4), round(lift + margin, 4)], "p_value": round(pv, 4)}


def finish(ctx, bid: str, xid: str, r: dict) -> dict:
    x = _get(ctx, bid, xid)
    if x["status"] != "running":
        raise MosError(f"{xid} is {x['status']}, not running")
    p, counts = json.loads(x["plan"]), r.get("counts", {})
    if set(counts) != set(p["variants"]):
        raise MosError(f"counts are needed for {' and '.join(p['variants'])}")
    for v in counts.values():
        if any(isinstance(v.get(k), bool) or not isinstance(v.get(k), int) for k in ("people", "converted")) or not 0 <= v["converted"] <= v["people"] or not v["people"]:
            raise MosError("each variant needs people, and converted no larger than people")
    if not r.get("decision") or not isinstance(r.get("guardrails"), str) or not r["guardrails"].strip():
        raise MosError("say what happened to the guardrails, and what you decided")
    ev = ctx.db.execute("SELECT 1 FROM evidence WHERE business_id=? AND id=?", (bid, r.get("evidence"))).fetchone()
    if not ev:
        raise MosError("the counts need an evidence id from this project")
    out = {**judge(p, counts, (now() - parse_time(x["started_at"])).total_seconds() / 86400), "counts": counts, "evidence": r["evidence"],
           "guardrails": r["guardrails"], "decision": r["decision"], "ended_at": iso()}
    with tx(ctx.db) as c:
        if not c.execute("UPDATE experiments SET status='decided', result=? WHERE business_id=? AND id=? AND status='running'", (canonical(out).decode(), bid, xid)).rowcount:
            raise MosError(f"{xid} changed meanwhile")
        audit.log(c, "agent", "experiment.finish", bid, id=xid, verdict=out["verdict"])
    return out


def listing(ctx, bid: str) -> list[dict]:
    ctx.require_business(bid)
    return [{"id": r["id"], "status": r["status"], "hypothesis": json.loads(r["plan"])["hypothesis"], "started_at": r["started_at"],
             "result": json.loads(r["result"]) if r["result"] else None}
            for r in ctx.db.execute("SELECT * FROM experiments WHERE business_id=? ORDER BY created_at DESC", (bid,))]
