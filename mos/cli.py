"""Command surface. Prints JSON; exit code 1 on refusal."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import __version__, adapters, approvals, audit, backup, budget, claims, creative, experiments, kill, measure, outreach, posting, posts, registry, schedule, seo, sources, voice, workspace
from .core import Ctx, MosError, redact, sha


def _tty():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise MosError("owner commands need an interactive terminal; an agent cannot run them")


def status(ctx, a):
    out = {"version": __version__, "owner_key_pinned": bool(ctx.db.execute("SELECT 1 FROM meta WHERE key='owner_pubkey'").fetchone()),
           "audit": audit.verify(ctx.db)[1], "external_writes": "none from here; a post you signed can be saved as a draft in your own Buffer",
           "projects_in": ctx.data.as_posix(), "businesses": {}}
    for r in ctx.db.execute("SELECT id FROM businesses ORDER BY id"):
        b = r["id"]
        if a.business and b != a.business:
            continue
        approvals.sweep(ctx, b)
        count = lambda s: ctx.db.execute("SELECT COUNT(*) FROM actions WHERE business_id=? AND status=?", (b, s)).fetchone()[0]
        out["businesses"][b] = {
            "profile": workspace.profile_state(ctx, b), "missing_context": workspace.missing_context(ctx, b), "budget": budget.status(ctx, b),
            "kill": kill.active(ctx, b), "pending": count("pending"), "approved": count("approved"),
            "needs_manual_check": count("unknown_outcome") + count("executing"),
            "evidence": {s: sum(e["state"] == s for e in workspace.evidence_state(ctx, b)) for s in ("fresh", "stale", "tampered")}}
    if a.business:
        ctx.require_business(a.business)
    return out


def review(ctx, a):
    ctx.require_business(a.business)
    approvals.sweep(ctx, a.business)
    return [{"action": r["id"], "type": r["type"], "status": r["status"], "manifest": json.loads(r["manifest"]),
             "payload": json.loads(r["payload"])} for r in
            ctx.db.execute("SELECT * FROM actions WHERE business_id=? AND status IN ('pending','approved','executing','unknown_outcome')", (a.business,))]


def owner_init(ctx, a):
    _tty()
    key = approvals.owner_key()
    if not key.exists():
        key.parent.mkdir(parents=True, exist_ok=True)
        print("Choose a passphrase only you know. It is never stored, and no agent should ever see it.")
        if subprocess.run([approvals.ssh_keygen(), "-t", "ed25519", "-C", "marketing-os-owner", "-f", str(key)]).returncode:
            raise MosError("key creation failed")
    if not approvals.key_is_protected(key):
        raise MosError(f"the owner key has no passphrase; delete {key} and run owner-init again")
    approvals.pin_owner(ctx, Path(str(key) + ".pub").read_text())
    return {"owner_key": "pinned"}


def approve(ctx, a):
    _tty()
    key = approvals.owner_key()
    if not key.exists() or not approvals.key_is_protected(key):
        raise MosError("no passphrase-protected owner key; run owner-init")
    r = approvals.get(ctx, a.business, a.action)
    digest = sha(r["manifest"].encode())[7:19]
    print(json.dumps({"manifest": json.loads(r["manifest"]), "payload": json.loads(r["payload"])}, indent=2))
    if input(f"\nThis is exactly what would run. Type {digest[:6]} to continue: ").strip() != digest[:6]:
        raise MosError("not confirmed; nothing was approved")
    approvals.record_approval(ctx, a.business, a.action, approvals.sign(r["manifest"].encode(), key))
    return {"approved": a.action}


def scheduled(ctx, a):
    if a.what == "on":
        return schedule.on(ctx, a.time, a.projects, a.with_claude)
    if a.what == "resume":
        return schedule.resume(ctx, a.project or "")
    return {"off": schedule.off, "status": schedule.status, "run": lambda c: schedule.run(c, force=True)}[a.what](ctx)


def read_text(s: str) -> str:
    """The words themselves, or @file: quotes and line breaks do not survive every shell."""
    if not s.startswith("@"):
        return s
    try:
        return Path(s[1:]).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        raise MosError(f"cannot read {s[1:]}: {type(e).__name__}") from None


def read_json(s: str):
    try:
        return json.loads(Path(s[1:]).read_text(encoding="utf-8") if s.startswith("@") else s)
    except (OSError, json.JSONDecodeError) as e:
        raise MosError(f"bad JSON input: {e}") from None


def parser():
    p = argparse.ArgumentParser(prog="python -m mos")
    s = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, *args):
        q = s.add_parser(name)
        for flags, kw in args:
            q.add_argument(*flags, **kw)
        q.set_defaults(fn=fn)

    A = lambda *f, **k: (f, k)
    biz, act, tsk = A("business"), A("action"), A("task")
    cmd("status", status, A("business", nargs="?"))
    cmd("onboard", lambda c, a: workspace.onboard(c, a.business, a.url, about=a.about), biz, A("url", nargs="?"), A("--about"))
    cmd("sources", lambda c, a: sources.find(a.names), A("names", nargs="+"))
    cmd("module", lambda c, a: workspace.module(c, a.business, a.name, a.state == "on"), biz, A("name"), A("state", choices=["on", "off"]))
    cmd("run", lambda c, a: workspace.daily(c, a.business, not a.no_refresh) if a.what == "daily" else schedule.weekly(c, a.business), biz, A("what", choices=["daily", "weekly"]), A("--no-refresh", action="store_true"))
    cmd("route", lambda c, a: registry.route(c, a.business, " ".join(a.text), a.expert), biz, A("text", nargs="+"), A("--expert"))
    cmd("experts", lambda c, a: registry.menu(c))
    cmd("check", lambda c, a: {"problems": claims.check(c, a.business, read_text(a.text))}, biz, A("text"))
    cmd("claim-add", lambda c, a: claims.add(c, a.business, read_text(a.claim), a.evidence, read_text(a.quote)), biz, A("claim"), A("evidence"), A("quote"))
    cmd("claims", lambda c, a: claims.listing(c, a.business), biz)
    cmd("claim-drop", lambda c, a: claims.drop(c, a.business, a.id), biz, A("id"))
    cmd("voice", lambda c, a: voice.brief(c, a.business), biz)
    cmd("voice-learn", lambda c, a: voice.learn(c, a.business, read_text("@" + a.file), a.source), biz, A("file"), A("--source", required=True))
    cmd("voice-edit", lambda c, a: voice.edit(c, a.business, read_text(a.before), read_text(a.after), a.why), biz, A("--before", required=True), A("--after", required=True), A("--why", default=""))
    cmd("voice-rule", lambda c, a: voice.rule(c, a.business, a.text, a.allow), biz, A("text"), A("--allow", action="store_true"))
    cmd("posts-check", lambda c, a: {"problems": posts.problems(c, a.business, a.campaign)}, biz, A("campaign"))
    cmd("posts-kit", lambda c, a: posts.build(c, a.business, a.campaign), biz, A("campaign"))
    cmd("posts-stage", lambda c, a: posts.stage_drafts(c, a.business, a.campaign, dict(x.split("=", 1) for x in a.channel)), biz, A("campaign"), A("--channel", action="append", required=True))
    cmd("handed-over", lambda c, a: approvals.handed_over(c, a.business, a.action, a.post_id, a.refused), biz, act, A("--post-id", default=""), A("--refused", default=""))
    cmd("registry", lambda c, a: registry.verify_all(c))
    cmd("integrations", lambda c, a: {"adapters": [{"source": n, "kind": k, "status": "manual", "fallback": f} for n, k, f in adapters.INVENTORY],
                                      "mock": "connected_write (local file only)"})
    cmd("evidence", lambda c, a: workspace.evidence_state(c, a.business), biz)
    cmd("evidence-add", lambda c, a: {"evidence": workspace.add_evidence(
        c, a.business, a.kind, a.source, Path(a.file).read_bytes(), Path(a.file).suffix, quality=a.quality,
        observed_at=a.observed_at, prop=a.property, filters=a.filters)},
        biz, A("kind"), A("source"), A("file"), A("--quality", required=True), A("--observed-at"), A("--property"), A("--filters"))
    cmd("account-add", lambda c, a: adapters.add_account(c, a.business, a.provider, a.account, a.scope, a.secret_ref),
        biz, A("provider"), A("account"), A("scope", choices=["read", "write"]), A("--secret-ref"))
    cmd("task-new", lambda c, a: {"task": workspace.new_task(c, a.business, a.kind, external=a.external)}, biz, A("kind"), A("--external", action="store_true"))
    cmd("task-advance", lambda c, a: workspace.advance(c, a.business, a.task, a.to), biz, tsk, A("to"))
    cmd("handoff", lambda c, a: workspace.handoff(c, a.business, a.task, read_json(a.json)), biz, tsk, A("json"))
    cmd("qa", lambda c, a: {"problems": workspace.qa(c, a.business, a.task)}, biz, tsk)
    camp = A("campaign")
    cmd("creative-check", lambda c, a: creative.spec(c, a.business, a.campaign) and "spec is valid", biz, camp)
    cmd("creative-render", lambda c, a: creative.render(c, a.business, a.campaign), biz, camp)
    cmd("creative-qc", lambda c, a: creative.qc(c, a.business, a.campaign), biz, camp)
    cmd("creative-package", lambda c, a: creative.package(c, a.business, a.campaign, a.reviewed), biz, camp, A("--reviewed", required=True))
    cmd("covers", lambda c, a: creative.covers(c, a.business, a.campaign), biz, camp)
    cmd("kit", lambda c, a: posting.kit(c, a.business, a.campaign), biz, camp)
    cmd("posted", lambda c, a: posting.posted(c, a.business, a.campaign, a.platform, a.url, a.hook, a.at),
        biz, camp, A("platform"), A("url"), A("--hook", required=True), A("--at"))
    cmd("post-result", lambda c, a: posting.result(c, a.business, a.url, read_json(a.metrics), a.at), biz, A("url"), A("metrics"), A("--at"))
    cmd("learn", lambda c, a: posting.learn(c, a.business), biz)
    cmd("drift", lambda c, a: posting.drift(c, a.business), biz)
    cmd("buffer-preview", lambda c, a: {"sent": False, "request": adapters.Buffer.request("preview", a.channel, read_json(a.payload))}, A("channel"), A("payload"))
    cmd("lead-add", lambda c, a: outreach.add_lead(c, a.business, read_json(a.json)), biz, A("json"))
    cmd("leads", lambda c, a: outreach.leads(c, a.business), biz)
    cmd("lead-erase", lambda c, a: outreach.erase(c, a.business, a.domain, a.reason), biz, A("domain"), A("reason"))
    cmd("leads-purge", lambda c, a: outreach.purge(c, a.business), biz)
    cmd("suppress", lambda c, a: outreach.suppress(c, a.business, a.target, a.reason), biz, A("target"), A("reason"))
    cmd("outreach-draft", lambda c, a: outreach.draft(c, a.business, read_json(a.json)), biz, A("json"))
    cmd("outreach-log", lambda c, a: outreach.record(c, a.business, a.domain, a.event), biz, A("domain"), A("event"))
    cmd("budget", lambda c, a: budget.status(c, a.business), biz)
    cmd("reserve", lambda c, a: budget.reserve(c, a.business, a.provider, a.sku, a.units, a.task), biz, A("provider"), A("sku"), A("units"), A("--task"))
    cmd("reconcile", lambda c, a: budget.reconcile(c, a.business, a.id, a.actual, a.receipt), biz, A("id"), A("actual"), A("receipt"))
    cmd("release", lambda c, a: budget.release(c, a.business, a.id, a.reason), biz, A("id"), A("reason"))
    cmd("stage", lambda c, a: {"action": approvals.stage(c, a.business, a.type, a.account, read_json(a.payload), a.asset, a.at, task_id=a.task)},
        biz, A("type"), A("account"), A("payload"), A("--asset", action="append"), A("--at"), A("--task"))
    cmd("stage-profile", lambda c, a: {"action": workspace.stage_profile(c, a.business)}, biz)
    cmd("stage-resume", lambda c, a: {"action": approvals.stage(c, a.business, "policy.resume", "local", {"scope": a.scope})}, biz, A("scope"))
    cmd("app-login", lambda c, a: creative.app_login(c, a.business, a.path), biz, A("--path"))
    cmd("creative-capture", lambda c, a: creative.capture(c, a.business, a.campaign, a.script), biz, camp, A("--script", default="shots.json"))
    cmd("metrics-import", lambda c, a: measure.ingest(c, a.business, a.file, a.source, a.property, a.start, a.end, a.note, a.observed_at),
        biz, A("file"), A("--source", required=True), A("--property", required=True), A("--start", required=True), A("--end", required=True), A("--note", required=True), A("--observed-at"))
    cmd("metrics-report", lambda c, a: measure.report(c, a.business), biz)
    cmd("campaign-new", lambda c, a: measure.campaign(c, a.business, a.campaign, a.objective, a.kpi), biz, camp, A("objective"), A("kpi"))
    cmd("campaigns", lambda c, a: measure.campaigns(c, a.business), biz)
    cmd("seo-audit", lambda c, a: seo.run(c, a.business, a.max, not a.no_browser), biz, A("--max", type=int, default=seo.MAX_PAGES), A("--no-browser", action="store_true"))
    exp = A("experiment")
    cmd("experiment-size", lambda c, a: {"people_needed_per_variant": experiments.needed(a.rate, a.change)}, A("rate", type=float), A("change", type=float))
    cmd("experiment-new", lambda c, a: experiments.new(c, a.business, a.experiment, read_json(a.json)), biz, exp, A("json"))
    cmd("experiment-start", lambda c, a: experiments.start(c, a.business, a.experiment, a.at), biz, exp, A("--at"))
    cmd("experiment-finish", lambda c, a: experiments.finish(c, a.business, a.experiment, read_json(a.json)), biz, exp, A("json"))
    cmd("experiments", lambda c, a: experiments.listing(c, a.business), biz)
    cmd("schedule", scheduled, A("what", choices=["on", "off", "status", "run", "resume"]), A("project", nargs="?"), A("--time", default="08:00"),
        A("--projects", nargs="+"), A("--with-claude", action="store_true"))
    cmd("backup", lambda c, a: backup.make(c))
    cmd("restore", lambda c, a: backup.restore(Path(a.file), Path(a.to)), A("file"), A("--to", required=True))
    cmd("review", review, biz)
    cmd("reject", lambda c, a: approvals.reject(c, a.business, a.action, a.reason), biz, act, A("reason"))
    cmd("execute", lambda c, a: approvals.execute(c, a.business, a.action), biz, act)
    cmd("kill", lambda c, a: {"canceled_actions": kill.engage(c, a.scope, a.reason)}, A("scope"), A("reason"))
    cmd("audit", lambda c, a: dict(zip(("ok", "detail"), audit.verify(c.db))))
    cmd("owner-init", owner_init)
    cmd("approve", approve, biz, act)
    return p


def main(argv=None) -> int:
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    if (argv or sys.argv[1:]) == ["guard"]:
        from . import guard
        return guard.main()
    a = parser().parse_args(argv)
    ctx = None
    try:
        ctx = Ctx()
        out = a.fn(ctx, a)
        print(redact(json.dumps({"ok": True, "result": out}, indent=2, ensure_ascii=False)))
        return 0
    except (MosError, OSError, KeyError, ValueError) as e:
        print(redact(json.dumps({"ok": False, "error": str(e) or type(e).__name__})))
        return 1
    finally:
        if ctx:
            ctx.close()
