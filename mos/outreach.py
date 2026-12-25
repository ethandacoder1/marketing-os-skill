"""Leads, opt-outs and one-to-one outreach. Nothing here sends anything.

A draft is a local text file the owner sends by hand. An automated send would be an `outreach.email` action, which needs the
owner's signature like any other write; check() then runs when it is staged, before it executes and again as it is claimed."""
from __future__ import annotations

import datetime as dt
import json
import re

from . import audit, kill, workspace
from .core import MosError, iso, now, parse_time, sha
from .db import tx

EMAIL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
DOMAIN = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}")
FREEMAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com", "me.com", "aol.com",
            "proton.me", "protonmail.com", "gmx.com", "qq.com", "163.com"}
STOP = {"replied", "bounced", "opted_out", "closed"}
EVENTS = STOP | {"sent"}
NEED = {"domain", "company", "contact", "role", "evidence_id", "fit", "confidence"}


def norm_domain(d: str) -> str:
    d = d.strip().lower().rstrip(".").removeprefix("www.")
    if not DOMAIN.fullmatch(d):
        raise MosError(f"not a plain domain: {d!r}")
    return d


def norm_email(e: str) -> str:
    e = e.strip().lower()
    if not EMAIL.fullmatch(e):
        raise MosError("not a plain email address")
    return e


def _key(value: str) -> str:
    """Opt-outs are kept as hashes, so they outlive deletion of the person's data."""
    return sha(value.encode())


def _cancel(c, bid: str, domain: str) -> int:
    ids = [r["id"] for r in c.execute("SELECT id,payload FROM actions WHERE business_id=? AND type='outreach.email' AND status IN ('pending','approved')", (bid,))
           if json.loads(r["payload"]).get("domain") == domain]
    c.executemany("UPDATE actions SET status='canceled', signature=NULL, updated_at=? WHERE id=?", [(iso(), i) for i in ids])
    return len(ids)


def suppressed(ctx, bid: str, *values: str) -> bool:
    return any(ctx.db.execute("SELECT 1 FROM suppression WHERE business_id=? AND key=?", (bid, _key(v))).fetchone() for v in values)


def suppress(ctx, bid: str, target: str, reason: str) -> dict:
    """An address blocks that person; a domain blocks the whole company. There is no command to undo it."""
    ctx.require_business(bid)
    t = norm_email(target) if "@" in target else norm_domain(target)
    with tx(ctx.db) as c:
        c.execute("INSERT OR IGNORE INTO suppression VALUES(?,?,?,?)", (bid, _key(t), reason, iso()))
        n = 0
        for r in c.execute("SELECT domain,contact FROM leads WHERE business_id=?", (bid,)).fetchall():
            if t in (r["domain"], r["contact"], r["contact"].split("@")[1]):
                n += _cancel(c, bid, r["domain"])
        audit.log(c, "operator", "outreach.suppress", bid, key=_key(t)[:23], reason=reason, canceled=n)
    return {"suppressed": True, "canceled_actions": n}


# ---------- leads ----------

def add_lead(ctx, bid: str, x: dict) -> dict:
    cfg = ctx.business_config(bid)
    if not cfg.get("modules", {}).get("outreach"):
        raise MosError(f"module 'outreach' is off for {bid}; the owner enables it in business.toml")
    if NEED - set(x) or set(x) - NEED:
        raise MosError(f"a lead has exactly: {', '.join(sorted(NEED))}")
    domain, contact = norm_domain(x["domain"]), norm_email(x["contact"])
    if domain in FREEMAIL:
        raise MosError("use the company's own domain, not a mailbox provider")
    if x["confidence"] not in ("high", "medium", "low") or not all(str(x[k]).strip() for k in ("company", "role", "fit")):
        raise MosError("a lead needs a company, a role, a fit reason, and confidence high, medium or low")
    if suppressed(ctx, bid, domain, contact, contact.split("@")[1]):
        raise MosError("this contact or company opted out; it cannot be added")
    ev = next((e for e in workspace.evidence_state(ctx, bid) if e["id"] == x["evidence_id"]), None)
    if not ev or ev["kind"] != "lead" or ev["state"] != "fresh":
        raise MosError("a lead needs fresh evidence of kind 'lead': a saved copy of the page that publishes the contact")
    path = ctx.db.execute("SELECT path FROM evidence WHERE business_id=? AND id=?", (bid, ev["id"])).fetchone()["path"]
    if contact not in {m.lower() for m in EMAIL.findall(ctx.ws(bid, path).read_text(encoding="utf-8", errors="ignore"))}:
        raise MosError("the address does not appear in that evidence; never guess or infer an email")
    with tx(ctx.db) as c:
        if c.execute("SELECT 1 FROM leads WHERE business_id=? AND domain=?", (bid, domain)).fetchone():
            raise MosError(f"{domain} is already a lead")
        c.execute("INSERT INTO leads VALUES(?,?,?,?,?,?,?,?,?)", (bid, domain, x["company"], contact, x["role"], ev["id"], x["fit"], x["confidence"], iso()))
        audit.log(c, "agent", "lead.add", bid, key=_key(domain)[:23])
    return {"lead": domain}


def lead(ctx, bid: str, domain: str):
    r = ctx.db.execute("SELECT * FROM leads WHERE business_id=? AND domain=?", (bid, norm_domain(domain))).fetchone()
    if not r:
        raise MosError(f"{domain} is not a lead of {bid}")
    return r


def history(ctx, bid: str, domain: str) -> list:
    return ctx.db.execute("SELECT * FROM outreach_log WHERE business_id=? AND domain=? ORDER BY at,rowid", (bid, domain)).fetchall()


def leads(ctx, bid: str) -> list[dict]:
    ctx.require_business(bid)
    out = []
    for r in ctx.db.execute("SELECT * FROM leads WHERE business_id=? ORDER BY domain", (bid,)).fetchall():
        h = history(ctx, bid, r["domain"])
        out.append({**{k: r[k] for k in ("domain", "company", "role", "fit", "confidence", "evidence_id", "created_at")},
                    "opted_out": suppressed(ctx, bid, r["domain"], r["contact"], r["contact"].split("@")[1]),
                    "sent": sum(e["event"] == "sent" for e in h), "last": h[-1]["event"] if h else None})
    return out


def erase(ctx, bid: str, domain: str, reason: str, block: bool = True) -> dict:
    """Deletes what is held about a lead: row, log, page snapshot, drafts and email payloads. The opt-out hash stays."""
    r = lead(ctx, bid, domain)
    d = r["domain"]
    if block:
        suppress(ctx, bid, r["contact"], reason)
    with tx(ctx.db) as c:
        _cancel(c, bid, d)
        acts = [a for a in c.execute("SELECT id,status,payload FROM actions WHERE business_id=? AND type='outreach.email'", (bid,)).fetchall()
                if json.loads(a["payload"]).get("domain") == d]
        if any(a["status"] == "executing" for a in acts):
            raise MosError("an email to this lead is being sent right now; try again when it has finished")
        c.executemany("DELETE FROM actions WHERE id=?", [(a["id"],) for a in acts])
        c.execute("DELETE FROM outreach_log WHERE business_id=? AND domain=?", (bid, d))
        c.execute("DELETE FROM leads WHERE business_id=? AND domain=?", (bid, d))
        files = [ctx.ws(bid, "approvals", f"{a['id']}.json") for a in acts] + list(ctx.ws(bid, "leads").glob(f"draft-{d}-*.txt"))
        e = c.execute("SELECT path FROM evidence WHERE business_id=? AND id=?", (bid, r["evidence_id"])).fetchone()
        if not c.execute("SELECT 1 FROM leads WHERE business_id=? AND evidence_id=?", (bid, r["evidence_id"])).fetchone() and \
                not c.execute("SELECT 1 FROM task_evidence WHERE business_id=? AND evidence_id=?", (bid, r["evidence_id"])).fetchone():
            c.execute("DELETE FROM evidence WHERE business_id=? AND id=?", (bid, r["evidence_id"]))
            files.append(ctx.ws(bid, e["path"]))
        audit.log(c, "operator", "lead.erase", bid, key=_key(d)[:23], reason=reason, files=len(files))
    for f in files:
        f.unlink(missing_ok=True)
    from . import backup
    return {"erased": True, "blocked_from_contact": block, "old_backups_replaced": backup.forget(ctx)}


def expired(ctx, bid: str) -> list[str]:
    limit = now() - dt.timedelta(days=ctx.policy["outreach"]["retention_days"])
    return [r["domain"] for r in ctx.db.execute("SELECT domain,created_at FROM leads WHERE business_id=?", (bid,)) if parse_time(r["created_at"]) < limit]


def purge(ctx, bid: str) -> dict:
    ctx.require_business(bid)
    gone = expired(ctx, bid)
    for d in gone:
        erase(ctx, bid, d, "retention period ended", block=False)
    return {"erased": len(gone)}


# ---------- outreach ----------

def check(ctx, bid: str, p: dict):
    """Every reason not to email this lead now. Read from the database each time, so an opt-out takes effect at once."""
    pol, cfg = ctx.policy["outreach"], ctx.business_config(bid)
    if set(p) - {"simulate"} != {"domain", "to", "subject", "body", "step"}:
        raise MosError("an outreach email has exactly: domain, to, subject, body, step")
    if not cfg.get("modules", {}).get("outreach"):
        raise MosError(f"module 'outreach' is off for {bid}; the owner enables it in business.toml")
    r = lead(ctx, bid, p["domain"])
    if p["domain"] != r["domain"] or p["to"] != r["contact"]:
        raise MosError("the recipient is not this lead's published contact")
    if suppressed(ctx, bid, r["domain"], r["contact"], r["contact"].split("@")[1]):
        raise MosError("this contact or company opted out")
    if any(json.loads(a["payload"])["domain"] == r["domain"] for a in
           ctx.db.execute("SELECT payload FROM actions WHERE business_id=? AND type='outreach.email' AND status='executing'", (bid,))):
        raise MosError("another email to this lead is being sent")
    h = history(ctx, bid, r["domain"])
    stop = next((e["event"] for e in h if e["event"] in STOP), None)
    if stop:
        raise MosError(f"outreach to this lead has ended: {stop}")
    sent = [e for e in h if e["event"] == "sent"]
    if p["step"] != len(sent) + 1 or not 1 <= p["step"] <= pol["max_steps"]:
        raise MosError(f"step must be {len(sent) + 1}, and at most {pol['max_steps']} emails go to one lead")
    if sent and now() - parse_time(sent[-1]["at"]) < dt.timedelta(days=pol["min_gap_days"]):
        raise MosError(f"wait {pol['min_gap_days']} days between emails to the same lead")
    day = iso(now() - dt.timedelta(days=1))
    if ctx.db.execute("SELECT COUNT(*) FROM outreach_log WHERE business_id=? AND event='sent' AND at>?", (bid, day)).fetchone()[0] >= pol["max_per_day"]:
        raise MosError(f"{pol['max_per_day']} emails already went out in the last 24 hours")
    problems = lint(ctx, bid, p)
    if problems:
        raise MosError("; ".join(problems))


def lint(ctx, bid: str, p: dict) -> list[str]:
    cfg = ctx.business_config(bid)
    o, body, subject = cfg.get("outreach", {}), p["body"], p["subject"]
    out = []
    address, sender = o.get("postal_address", "").strip(), o.get("sender", "").strip()
    if not address or not sender:
        out.append("business.toml [outreach] needs sender and postal_address; US law requires a real postal address in every marketing email")
    elif address not in body or sender not in body:
        out.append("the body must include the sender name and postal address exactly as set in business.toml")
    if not re.search(r"\b(unsubscribe|opt out|not to hear from (me|us)|stop emailing)\b", body, re.I):
        out.append("the body must say how to opt out")
    if not subject.strip() or "\n" in subject or "\r" in subject:
        out.append("the subject must be one non-empty line")
    if p["step"] == 1 and re.match(r"\s*(re|fwd?)\s*:", subject, re.I):
        out.append("a first email must not pretend to be a reply")
    if re.search(r"\{\{|\{[a-z_]+\}|\[(name|company|first name)\]|\bTODO\b", subject + body, re.I):
        out.append("a placeholder was left in the text")
    known = {e["id"]: e["state"] for e in workspace.evidence_state(ctx, bid)}
    return out + workspace.check_text(subject + "\n" + body, known)


def draft(ctx, bid: str, p: dict) -> dict:
    """Checks an email and writes it for the owner to send by hand."""
    ctx.require_business(bid)
    kill.check(ctx, bid)
    check(ctx, bid, p)
    f = ctx.ws(bid, "leads", f"draft-{p['domain']}-{p['step']}.txt")
    f.write_text(f"MANUAL SEND. Nothing has been sent. After sending: mos outreach-log {bid} {p['domain']} sent\n\n"
                 f"To: {p['to']}\nSubject: {p['subject']}\n\n{p['body']}\n", encoding="utf-8", newline="\n")
    audit.log(ctx.db, "agent", "outreach.draft", bid, key=_key(p["domain"])[:23], step=p["step"])
    return {"draft": ctx.rel(bid, f), "status": "manual_required"}


def record(ctx, bid: str, domain: str, event: str, action: str | None = None, c=None) -> dict:
    if event not in EVENTS:
        raise MosError(f"event must be one of {', '.join(sorted(EVENTS))}")
    r = lead(ctx, bid, domain)
    if event == "opted_out":
        suppress(ctx, bid, r["contact"], "asked not to be contacted")

    def write(c):
        c.execute("INSERT INTO outreach_log VALUES(?,?,?,?,?)", (bid, r["domain"], event, action, iso()))
        if event in STOP:
            _cancel(c, bid, r["domain"])
        audit.log(c, "operator", f"outreach.{event}", bid, key=_key(r["domain"])[:23])
    if c is not None:
        write(c)
    else:
        with tx(ctx.db) as c2:
            write(c2)
    return {"domain": r["domain"], "event": event}
