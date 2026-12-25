"""Onboarding, evidence, tasks, QA, and the daily run for one business at a time."""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__, adapters, approvals, audit, budget, fetch, kill
from .core import SECRET, MosError, canonical, iso, now, parse_time, sha, sha_file
from .db import tx

DIRS = (".agents", "research", "campaigns", "assets", "leads", "approvals", "analytics", "experiments", "reports")
# Facts the owner must supply or confirm. Each stays listed as missing until context.md fills it in.
REQUIRED = ["Product", "Pricing", "Value proposition", "Audience and ICP", "Competitors", "Differentiators",
            "Brand voice", "Verified claims", "Exclusions", "Conversion events", "Baseline metrics"]
HANDOFF = {"business_id", "task_id", "campaign_id", "skill_version", "status", "inputs", "evidence_refs", "assumptions",
           "artifact_paths", "estimated_cost", "actual_cost", "risks", "approval_required", "next_action"}


# ---------- profile ----------

def profile_hash(ctx, bid: str) -> str:
    """Covers the price file too, so enabling a paid service re-opens owner approval."""
    files = [ctx.ws(bid, "business.toml"), ctx.ws(bid, "context.md"), ctx.root / "config" / "provider_prices.json"]
    return sha(canonical([sha_file(f) for f in files]))


def profile_state(ctx, bid: str) -> str:
    b = ctx.require_business(bid)
    if b["profile_status"] != "approved":
        return "draft"
    return "approved" if b["profile_hash"] == profile_hash(ctx, bid) else "changed_since_approval"


def require_approved_profile(ctx, bid: str):
    s = profile_state(ctx, bid)
    if s != "approved":
        raise MosError(f"business profile is {s}; the owner must approve it first (stage-profile, then approve)")


def stage_profile(ctx, bid: str) -> str:
    return approvals.stage(ctx, bid, "profile.approve", "local", {"profile_hash": profile_hash(ctx, bid)})


def sections(text: str) -> dict[str, str]:
    return {m[0].strip(): m[1].strip() for m in re.findall(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.M | re.S)}


def missing_context(ctx, bid: str) -> list[str]:
    got = sections(ctx.ws(bid, "context.md").read_text(encoding="utf-8"))
    return [k for k in REQUIRED if not got.get(k) or "MISSING" in got[k]]


def onboard(ctx, bid: str, url: str | None = None, fetcher=fetch.get, sleep=None, about: str | None = None) -> dict:
    """Any project: one with a website, or one without (an app, a shop, an event, a channel, a topic) described in the owner's words."""
    from .core import check_slug
    check_slug(bid)
    about = " ".join((about or "").split())
    if not url and len(about.split()) < 3:
        raise MosError("give a website, or --about with a sentence saying what this is")
    url = fetch.clean_url(url) if url else ""
    if ctx.db.execute("SELECT 1 FROM businesses WHERE id=?", (bid,)).fetchone():
        raise MosError(f"{bid} is already onboarded")
    root = ctx.ws(bid)
    if root.exists():
        raise MosError(f"workspaces/{bid} already exists without a database row; inspect it before onboarding")
    domain = urlsplit(url).hostname.removeprefix("www.") if url else ""
    # Crawl before creating anything, so a typo or an offline site leaves no half-made workspace.
    kw = {"sleep": sleep} if sleep else {}
    pages = fetch.crawl(url, [domain], ctx.policy["fetch"], fetcher, **kw) if url else []
    ok = [p for p in pages if "facts" in p]
    for d in DIRS:
        (root / d).mkdir(parents=True)
    (root / "business.toml").write_text(
        f'id = "{bid}"\nwebsite = "{url}"\nobjective = "unset"           # owner picks one conversion objective\n'
        f'monthly_budget_usd = 0         # owner sets; $0 refuses every paid call\n'
        f'approval = "required_for_external_actions"\nallowed_domains = {json.dumps([domain] if domain else [])}\n'
        f'link_domains = []              # other places links may go: an app store, a booking page, a profile\n'
        f'allowed_accounts = []          # "provider:account_id", verified by the owner\n\n'
        f'[modules]\nsocial = true\nvideo = true\noutreach = false\nseo = false\ncro = true\nads = false\n\n'
        f'[brand]\nvoice = "unset"\nclaims = "verified_only"\n', encoding="utf-8", newline="\n")
    (root / "integrations.toml").write_text(
        "# Account IDs and secret references (env:NAME or keyring:NAME). Never put a secret here.\n", encoding="utf-8", newline="\n")
    (root / "context.md").write_text("pending\n", encoding="utf-8", newline="\n")
    with tx(ctx.db) as c:
        c.execute("INSERT INTO businesses(id,domain,created_at) VALUES(?,?,?)", (bid, domain, iso()))
        audit.log(c, "agent", "business.onboard", bid, domain=domain)
    lines, facts = [], {}
    if about:
        eid = add_evidence(ctx, bid, "note", "owner statement in chat", about.encode(), "txt", quality="owner_stated")
        facts["Product"] = f"[owner] {about} (ev:{eid})"
    for p in ok:
        eid = add_evidence(ctx, bid, "page", p["url"], p["body"], "html", quality="observed")
        f = p["facts"]
        add_note = [f'- [observed] {p["url"]} title: "{f["title"]}" (ev:{eid})']
        if f["description"]:
            add_note.append(f'- [observed] description: "{f["description"]}" (ev:{eid})')
        add_note += [f'- [observed] {h["level"]}: "{h["text"]}" (ev:{eid})' for h in f["headings"][:12]]
        if f["prices"]:
            add_note.append(f'- [observed] price-like text, meaning unconfirmed: {", ".join(f["prices"])} (ev:{eid})')
        if f["client_rendered_suspect"]:
            add_note.append(f"- [gap] little server-rendered text ({f['text_chars']} characters); read the rendered page in a browser (ev:{eid})")
        lines += add_note
    lines += [f"- [gap] {p['url']}: {p['status']}, not captured" for p in pages if "facts" not in p]
    body = f"# {bid} context (DRAFT, not approved)\n\nUpdated {iso()}. Tags: [observed] cites evidence; [hypothesis] is a guess; [owner] is an owner statement.\n\n"
    body += "## Website observations\n" + "\n".join(lines or ["- [gap] no website"]) + "\n\n"
    body += "\n".join(f"## {k}\n{facts.get(k, 'MISSING: owner confirmation or evidence required.')}\n" for k in REQUIRED)
    (root / "context.md").write_text(body, encoding="utf-8", newline="\n")
    (root / ".agents" / "product-marketing.md").write_text(
        "# Product marketing context (adapter)\n\nCanonical facts live in ../context.md. Read that file; "
        "do not copy facts here. Anything marked MISSING or [hypothesis] is not a fact.\n", encoding="utf-8", newline="\n")
    return {"business": bid, "domain": domain, "pages_captured": len(ok), "evidence": len(ok) + bool(about),
            "profile": "draft", "missing_context": missing_context(ctx, bid)}


def module(ctx, bid: str, name: str, on: bool) -> dict:
    """Turns a kind of work on when the owner asks for it. Nothing here can send, post or spend; those still need a signature."""
    if name not in ("social", "video", "outreach", "seo", "cro"):
        raise MosError("modules are social, video, outreach, seo and cro; ads spend money, so only the owner enables them, in business.toml")
    if not isinstance(ctx.business_config(bid).get("modules"), dict):
        raise MosError("business.toml has no [modules] section")
    p = ctx.ws(bid, "business.toml")
    t, n = re.subn(rf"(?m)^{name}\s*=\s*(true|false)", f"{name} = {str(on).lower()}", p.read_text(encoding="utf-8"), count=1)
    p.write_text(t if n else t.replace("[modules]\n", f"[modules]\n{name} = {str(on).lower()}\n", 1), encoding="utf-8", newline="\n")
    audit.log(ctx.db, "operator", "module", bid, name=name, on=on)
    return {"modules": ctx.business_config(bid)["modules"]}


# ---------- evidence ----------

def add_evidence(ctx, bid: str, kind: str, source: str, data: bytes, ext: str, *, quality: str,
                 observed_at: str | None = None, prop: str | None = None, filters: str | None = None) -> str:
    ctx.require_business(bid)
    if kind not in ctx.policy["freshness_days"]:
        raise MosError(f"unknown evidence kind {kind!r}")
    if quality not in ("observed", "estimated", "owner_stated"):
        raise MosError("quality must be observed, estimated or owner_stated")
    if SECRET.search(data.decode("utf-8", "ignore")) and kind != "page":
        raise MosError("evidence contains something that looks like a credential; remove it first")
    at = parse_time(observed_at) if observed_at else now()
    if at > now() + dt.timedelta(minutes=5):
        raise MosError("observed_at is in the future")
    if kind in ("metric", "browser", "export"):
        if not prop or not filters:
            raise MosError(f"{kind} evidence needs the property and the filters/date range it was read with")
    if kind == "browser":
        host = urlsplit(source).hostname or ""
        if urlsplit(source).scheme != "https" or host not in ctx.policy["browser"]["hosts"] + ctx.business_config(bid)["allowed_domains"]:
            raise MosError(f"browser evidence host {host!r} is not allowlisted")
        if f"browser:{prop}" not in ctx.business_config(bid)["allowed_accounts"]:
            raise MosError(f"property {prop!r} is not in allowed_accounts for {bid} (add \"browser:{prop}\")")
    eid = "ev-" + uuid.uuid4().hex[:10]
    # Lead pages hold other people's contact details: they stay in the git-ignored folder.
    folder = "analytics" if kind in ("metric", "export", "browser") else "leads" if kind == "lead" else "research"
    p = ctx.ws(bid, folder, f"{eid}.{re.sub('[^a-z0-9]', '', ext.lower()) or 'txt'}")
    p.write_bytes(data)
    with tx(ctx.db) as c:
        c.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (bid, eid, source, iso(at), prop, filters, kind, quality, ctx.rel(bid, p), sha_file(p)))
        audit.log(c, "agent", "evidence.add", bid, id=eid, kind=kind, source=source)
    return eid


def evidence_state(ctx, bid: str) -> list[dict]:
    out = []
    for r in ctx.db.execute("SELECT * FROM evidence WHERE business_id=? ORDER BY observed_at", (bid,)):
        p = ctx.ws(bid, r["path"])
        intact = p.is_file() and sha_file(p) == r["hash"]
        age = now() - parse_time(r["observed_at"])
        stale = age > dt.timedelta(days=ctx.policy["freshness_days"][r["kind"]])
        out.append({"id": r["id"], "kind": r["kind"], "source": r["source"], "observed_at": r["observed_at"],
                    "state": "tampered" if not intact else "stale" if stale else "fresh"})
    return out


# ---------- tasks ----------

FLOW = {"queued": {"researching", "drafting"}, "researching": {"drafting"}, "drafting": {"QA"},
        "QA": {"drafting", "awaiting_approval", "verified"}, "awaiting_approval": set()}
TERMINAL = {"blocked", "failed", "canceled"}


def task(ctx, bid: str, tid: str):
    r = ctx.db.execute("SELECT * FROM tasks WHERE business_id=? AND id=?", (bid, tid)).fetchone()
    if not r:
        raise MosError(f"no task {tid} in {bid}")
    return r


def new_task(ctx, bid: str, kind: str, *, external: bool = False, skill_version: str = __version__) -> str:
    ctx.require_business(bid)
    kill.check(ctx, bid)
    tid = "t-" + uuid.uuid4().hex[:10]
    with tx(ctx.db) as c:
        n = c.execute("SELECT COUNT(*) FROM tasks WHERE business_id=? AND state NOT IN ('verified','blocked','failed','canceled','rejected')", (bid,)).fetchone()[0]
        if n >= ctx.policy["limits"]["active_tasks_per_business"]:
            raise MosError(f"{n} active tasks already; finish or cancel some first")
        c.execute("INSERT INTO tasks(business_id,id,kind,local_only,skill_version,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                  (bid, tid, kind, int(not external), skill_version, iso(), iso()))
        audit.log(c, "agent", "task.new", bid, id=tid, kind=kind)
    return tid


def advance(ctx, bid: str, tid: str, to: str):
    """approved/executing are unreachable from here: only the executor moves actions that far."""
    r = task(ctx, bid, tid)
    if to not in FLOW.get(r["state"], set()) and not (to in TERMINAL and r["state"] in FLOW):
        raise MosError(f"task {tid}: {r['state']} -> {to} is not allowed")
    if to in ("verified", "awaiting_approval"):
        h = json.loads(r["handoff"] or "{}")
        if r["qa_status"] != "pass" or r["qa_hash"] != _artifact_hash(ctx, bid, h):
            raise MosError("QA has not passed on the current artifacts")
        if to == "verified" and (not r["local_only"] or h.get("approval_required")):
            raise MosError("this task has an external effect; it needs approval, not local completion")
        if to == "awaiting_approval" and not ctx.db.execute(
                "SELECT 1 FROM actions WHERE business_id=? AND task_id=? AND status='pending'", (bid, tid)).fetchone():
            raise MosError("stage the exact action before asking for approval")
    with tx(ctx.db) as c:
        n = c.execute("UPDATE tasks SET state=?, updated_at=? WHERE business_id=? AND id=? AND state=?",
                      (to, iso(), bid, tid, r["state"])).rowcount
        if not n:
            raise MosError(f"task {tid} changed concurrently")
        audit.log(c, "agent", "task.state", bid, id=tid, frm=r["state"], to=to)


def _artifact_hash(ctx, bid: str, h: dict) -> str:
    return sha(canonical([[a, sha_file(ctx.ws(bid, a))] for a in h.get("artifact_paths", []) if ctx.ws(bid, a).is_file()]))


def handoff(ctx, bid: str, tid: str, h: dict):
    r = task(ctx, bid, tid)
    if r["state"] not in ("drafting", "researching", "queued"):
        raise MosError(f"cannot attach a handoff in state {r['state']}")
    gap = HANDOFF - set(h)
    if gap:
        raise MosError(f"handoff missing: {', '.join(sorted(gap))}")
    if h["business_id"] != bid or h["task_id"] != tid:
        raise MosError("handoff belongs to a different business or task")
    if not h["evidence_refs"]:
        raise MosError("handoff has no evidence_refs; record evidence first or mark the task blocked")
    for a in h["artifact_paths"]:
        if not ctx.ws(bid, a).is_file():
            raise MosError(f"artifact not found: {a}")
    known = {x[0] for x in ctx.db.execute("SELECT id FROM evidence WHERE business_id=?", (bid,))}
    bad = set(h["evidence_refs"]) - known
    if bad:
        raise MosError(f"evidence not in this business: {', '.join(sorted(bad))}")
    with tx(ctx.db) as c:
        c.execute("DELETE FROM task_evidence WHERE business_id=? AND task_id=?", (bid, tid))
        c.executemany("INSERT INTO task_evidence VALUES(?,?,?)", [(bid, tid, e) for e in sorted(set(h["evidence_refs"]))])
        c.execute("UPDATE tasks SET handoff=?, qa_status=NULL, qa_hash=NULL, updated_at=? WHERE business_id=? AND id=?",
                  (canonical(h).decode(), iso(), bid, tid))


# ---------- QA ----------

NUMERIC_CLAIM = re.compile(r"(\d[\d,.]*\s?%|[$€£]\s?\d|\b\d[\d,.]*\+?\s?(?:x\b|users|customers|students|subscribers|reviews|schools|companies|downloads))", re.I)
OVERCLAIM = re.compile(r"(?<!\w)(guarantee[ds]?|risk[- ]free|go viral|#\s?1\b|no\.\s?1\b|number one\b|top[- ]rated|best[- ](?:in|ever|selling)\b"
                       r"|the best\b|proven to|scientifically proven|everyone (?:loves|uses))", re.I)
LABEL = re.compile(r"\[(hypothesis|estimated|proposal|owner|gap|budget)\]", re.I)


def check_text(text: str, known: dict[str, str]) -> list[str]:
    """Deterministic checks only. Judgement about relevance and tone belongs to the mos-qa agent."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        refs = re.findall(r"\(ev:(ev-[0-9a-f]{10})\)", line)
        for e in refs:
            if known.get(e) != "fresh":
                out.append(f"line {n}: evidence {e} is {known.get(e, 'not in this business')}")
        if "[observed]" in line and not refs:
            out.append(f"line {n}: [observed] without an evidence reference")
        if NUMERIC_CLAIM.search(line) and not refs and not LABEL.search(line):
            out.append(f"line {n}: numeric claim without evidence or a label")
        if OVERCLAIM.search(line) and not refs:
            out.append(f"line {n}: unsupported superlative or guarantee")
        if SECRET.search(line):
            out.append(f"line {n}: looks like a credential")
    return out


def qa(ctx, bid: str, tid: str) -> list[str]:
    r = task(ctx, bid, tid)
    if r["state"] != "QA":
        raise MosError(f"task is {r['state']}; move it to QA first")
    h = json.loads(r["handoff"] or "{}")
    known = {e["id"]: e["state"] for e in evidence_state(ctx, bid)}
    problems = [] if h.get("artifact_paths") else ["no artifacts attached"]
    for a in h.get("artifact_paths", []):
        p = ctx.ws(bid, a)
        if p.suffix.lower() in (".md", ".txt", ".html", ".json"):
            problems += [f"{a} {x}" for x in check_text(p.read_text(encoding="utf-8"), known)]
    with tx(ctx.db) as c:
        c.execute("UPDATE tasks SET qa_status=?, qa_hash=?, updated_at=? WHERE business_id=? AND id=?",
                  ("fail" if problems else "pass", _artifact_hash(ctx, bid, h), iso(), bid, tid))
        audit.log(c, "qa", "task.qa", bid, id=tid, problems=len(problems))
    return problems


# ---------- daily ----------

def lock(ctx, bid: str, holder: str, minutes: int = 15):
    with tx(ctx.db) as c:
        r = c.execute("SELECT * FROM locks WHERE business_id=?", (bid,)).fetchone()
        if r and parse_time(r["expires_at"]) > now():
            raise MosError(f"another run holds {bid} until {r['expires_at']}")
        c.execute("INSERT OR REPLACE INTO locks VALUES(?,?,?)", (bid, holder, iso(now() + dt.timedelta(minutes=minutes))))


def unlock(ctx, bid: str, holder: str):
    ctx.db.execute("DELETE FROM locks WHERE business_id=? AND holder=?", (bid, holder))


def gates(ctx, bid: str, missing: list[str], ev: list[dict]) -> list[tuple[str, str, str]]:
    """Readiness gates adapted from OpenMarketing startup-diagnosis, in dependency order."""
    cfg = ctx.business_config(bid)
    has = lambda *k: not any(x in missing for x in k)
    metrics = [e for e in ev if e["kind"] in ("metric", "export", "browser") and e["state"] == "fresh"]
    return [
        ("Context", "ready" if has("Product", "Pricing") and cfg["objective"] != "unset" else "blocked",
         "Confirm the product, pricing and one conversion objective with the owner."),
        ("Conversion", "ready" if has("Conversion events") else "blocked",
         "Define the conversion event chain, for example visit, signup, activated, paid."),
        ("Measurement", "ready" if metrics and has("Baseline metrics") else "blocked",
         "Record a baseline: read analytics in an approved Chrome tab or supply an export."),
        ("Message", "ready" if has("Audience and ICP", "Value proposition", "Verified claims") else "blocked",
         "Confirm the audience, value proposition and the claims you can prove."),
        ("Scale", "unknown", "Run one measured campaign before adding channels."),
    ]


def daily(ctx, bid: str, refresh: bool = True, fetcher=fetch.get, sleep=None) -> dict:
    ctx.require_business(bid)
    kill.check(ctx, bid)
    holder = uuid.uuid4().hex
    lock(ctx, bid, holder)
    try:
        cfg, blockers = ctx.business_config(bid), []
        if refresh and cfg["website"]:
            try:
                for p in fetch.crawl(cfg["website"], cfg["allowed_domains"], {**ctx.policy["fetch"], "max_pages": 1}, fetcher,
                                     **({"sleep": sleep} if sleep else {})):
                    if "facts" in p:
                        add_evidence(ctx, bid, "page", p["url"], p["body"], "html", quality="observed")
                    else:
                        blockers.append(f"{p['url']}: {p['status']}")
            except MosError as e:
                blockers.append(f"site refresh failed: {e}")
        from . import measure, outreach, posting
        approvals.sweep(ctx, bid)
        try:
            blockers += [f"product code changed since {n} was made; refilm or confirm it" for n in posting.drift(ctx, bid).get("changed", {})]
        except MosError as e:
            blockers.append(str(e))
        old = outreach.expired(ctx, bid)
        if old:
            blockers.append(f"{len(old)} leads are past the retention period; run leads-purge")
        ev, missing, state = evidence_state(ctx, bid), missing_context(ctx, bid), profile_state(ctx, bid)
        if not ev:
            raise MosError("no evidence on file; the daily run has nothing to stand on")
        g = gates(ctx, bid, missing, ev)
        binding = next((x for x in g if x[1] != "ready"), g[-1])
        pending = ctx.db.execute("SELECT id,type,status FROM actions WHERE business_id=? AND status IN ('pending','approved','executing','unknown_outcome')", (bid,)).fetchall()
        b = budget.status(ctx, bid)
        tid = new_task(ctx, bid, "daily")
        advance(ctx, bid, tid, "researching")
        fresh = [e for e in ev if e["state"] == "fresh"]
        bullets = lambda xs, empty: "\n".join(f"- {x}" for x in xs) or f"- {empty}"
        page = next((e for e in reversed(fresh) if e["kind"] == "page"), None)
        obs = []
        if page:
            row = ctx.db.execute("SELECT path FROM evidence WHERE business_id=? AND id=?", (bid, page["id"])).fetchone()
            f, _ = fetch.parse(ctx.ws(bid, row["path"]).read_bytes())
            obs = [f'[observed] {page["source"]} title is "{f["title"]}" (ev:{page["id"]})']
            if f["client_rendered_suspect"]:
                obs.append(f"[gap] the server response has {f['text_chars']} characters of text; content is probably client-rendered (ev:{page['id']})")
        obs += [f"[gap] evidence {e['id']} ({e['kind']}) is {e['state']}" for e in ev if e["state"] != "fresh"]
        text = (f"# Daily brief: {bid}\n\nGenerated {iso()} by marketing-os {__version__}. Draft only; nothing was published, sent or spent.\n\n"
                f"## Next action\n- [proposal] Binding constraint: **{binding[0]}** ({binding[1]}). {binding[2]}\n\n"
                f"## Observations\n{bullets(obs, '[gap] no fresh page evidence')}\n\n"
                f"## Metrics\n{bullets(measure.lines(ctx, bid), 'See analytics evidence on file' if any(e['kind'] in ('metric', 'export', 'browser') for e in fresh) else '[gap] insufficient data: no analytics evidence is connected or recorded')}\n\n"
                f"## Readiness gates\n{bullets([f'{n}: {s}' for n, s, _ in g], '')}\n\n"
                f"## Missing context\n{bullets(missing, 'none')}\n\n"
                f"## Blockers\n{bullets(blockers + ([f'business profile is {state}'] if state != 'approved' else []), 'none')}\n\n"
                f"## Waiting on the owner\n{bullets([f'{r[0]} {r[1]}: {r[2]}' for r in pending], 'nothing staged')}\n\n"
                f"## Budget\n- [budget] global {b['global']}; workspace {b['workspace']}; open reservations {b['open_reservations']}\n")
        out = ctx.ws(bid, "reports", f"daily-{now():%Y-%m-%d}-{tid}.md")
        out.write_text(text, encoding="utf-8", newline="\n")
        h = {"business_id": bid, "task_id": tid, "campaign_id": None, "skill_version": __version__, "status": "draft",
             "inputs": ["business.toml", "context.md"], "evidence_refs": [e["id"] for e in fresh], "assumptions": [],
             "artifact_paths": [ctx.rel(bid, out)], "estimated_cost": 0, "actual_cost": 0, "risks": blockers,
             "approval_required": False, "next_action": binding[2]}
        handoff_err = None
        try:
            handoff(ctx, bid, tid, h)
            advance(ctx, bid, tid, "drafting")
            advance(ctx, bid, tid, "QA")
            problems = qa(ctx, bid, tid)
            if problems:
                raise MosError("; ".join(problems))
            advance(ctx, bid, tid, "verified")
        except MosError as e:
            handoff_err = str(e)
            advance(ctx, bid, tid, "blocked")
        return {"task": tid, "state": task(ctx, bid, tid)["state"], "report": ctx.rel(bid, out), "binding_constraint": binding[0],
                "next_action": binding[2], "missing_context": missing, "blockers": blockers + ([handoff_err] if handoff_err else []),
                "evidence_refs": h["evidence_refs"]}
    finally:
        unlock(ctx, bid, holder)
