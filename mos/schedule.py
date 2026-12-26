"""The daily run, and its switch. Off until the owner turns it on.

The normal run is plain Python: it uses no Claude usage and costs nothing. It reads public pages and local files, and writes reports.
It cannot approve, post, send or spend. One Claude drafting step a day can be added, which does draw on the owner's Claude plan."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from xml.sax.saxutils import escape, unescape

from . import audit, backup, claims, experiments, fetch, kill, measure, posting, workspace
from .core import MosError, iso, now, parse_time, redact
from .db import tx

TASK = r"\MarketingOS\Daily"
MARK = "# marketing-os daily"
FAILS = 3  # in a row, then that project is paused until the owner looks
RETRIES = (5, 20)  # seconds; doubled-and-then-some waits for a site that is briefly down
STALE_MIN = 45
CLAUDE_MIN, CLAUDE_TURNS = 15, 40


# ---------- the switch ----------

def _state(ctx) -> dict:
    r = ctx.db.execute("SELECT value FROM meta WHERE key='schedule'").fetchone()
    return {"on": False, "time": "08:00", "projects": [], "claude": False, **(json.loads(r["value"]) if r else {})}


def _save(ctx, s: dict, why: str):
    with tx(ctx.db) as c:
        c.execute("INSERT OR REPLACE INTO meta VALUES('schedule',?)", (json.dumps(s, sort_keys=True),))
        audit.log(c, "operator", f"schedule.{why}", **s)


def task_xml(root: Path, at: str) -> str:
    """A task for this user only: no administrator rights, no stored password, never wakes the computer, catches up if it was off."""
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<RegistrationInfo><Description>Marketing OS daily run. Turn it off with: mos schedule off</Description></RegistrationInfo>
<Triggers><CalendarTrigger><StartBoundary>2026-01-01T{at}:00</StartBoundary><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger></Triggers>
<Principals><Principal id="A"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><WakeToRun>false</WakeToRun>
<ExecutionTimeLimit>PT1H</ExecutionTimeLimit></Settings>
<Actions Context="A"><Exec><Command>{escape(str(quiet if quiet.is_file() else exe))}</Command><Arguments>-m mos.schedule</Arguments>
<WorkingDirectory>{escape(str(root))}</WorkingDirectory></Exec></Actions></Task>"""


def _schtasks(*args: str) -> subprocess.CompletedProcess:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "schtasks.exe")
    if not exe.is_file():
        raise MosError("Windows Task Scheduler was not found")
    return subprocess.run([str(exe), *args], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=60)


def _cron(*args: str) -> subprocess.CompletedProcess:
    """The same three verbs on macOS and Linux: one marked line in this user's own crontab, and no other line is touched."""
    exe = shutil.which("crontab")
    if not exe:
        raise MosError("scheduling needs Windows Task Scheduler or cron; without either, run `python -m mos.schedule` yourself")
    call = lambda *a, **k: subprocess.run([exe, *a], capture_output=True, text=True, errors="replace", timeout=60, **k)
    now_there = call("-l", stdin=subprocess.DEVNULL)
    if now_there.returncode and "no crontab" not in now_there.stderr.lower():
        return now_there  # unreadable is not empty: writing now could wipe the owner's other jobs
    lines = now_there.stdout.splitlines() if not now_there.returncode else []
    mine = [x for x in lines if x.endswith(MARK)]
    if args[0] == "/Query":
        return subprocess.CompletedProcess(args, 0 if mine else 1, "", "")
    keep = [x for x in lines if x not in mine]
    if args[0] == "/Create":
        xml = Path(args[args.index("/XML") + 1]).read_text(encoding="utf-16")
        hour, minute = re.search(r"T(\d\d):(\d\d)", xml).groups()
        where, py = shlex.quote(unescape(re.search(r"<WorkingDirectory>(.*?)</WorkingDirectory>", xml)[1])), shlex.quote(sys.executable)
        keep.append(f"{int(minute)} {int(hour)} * * * cd {where} && {py} -m mos.schedule {MARK}".replace("%", "\\%"))
    return call("-", input="".join(f"{x}\n" for x in keep))


_tasks = _schtasks if sys.platform == "win32" else _cron


def on(ctx, at: str = "08:00", projects: list[str] | None = None, claude: bool = False, tasks=_tasks) -> dict:
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
        raise MosError("time looks like 08:00")
    for b in projects or []:
        ctx.require_business(b)
    if os.environ.get("MOS_DATA"):
        raise MosError("MOS_DATA is set only in this window, so the daily run would not see it; use `tools/install.py --data <folder>` instead")
    f = ctx.data / "runtime" / "schedule.xml"
    f.write_text(task_xml(ctx.root, at), encoding="utf-16")
    r = tasks("/Create", "/TN", TASK, "/XML", str(f), "/F")
    f.unlink(missing_ok=True)
    if r.returncode:
        raise MosError(f"the system scheduler refused the task: {(r.stderr or r.stdout).strip()[-200:]}")
    _save(ctx, {"on": True, "time": at, "projects": projects or [], "claude": claude}, "on")
    return status(ctx, tasks)


def off(ctx, tasks=_tasks) -> dict:
    """The switch goes first, so even a task that Windows will not delete does nothing when it fires."""
    _save(ctx, {**_state(ctx), "on": False}, "off")
    r = tasks("/Delete", "/TN", TASK, "/F")
    gone = r.returncode == 0 or tasks("/Query", "/TN", TASK).returncode != 0
    return {**status(ctx, tasks), "system_task": "removed" if gone else "could not be removed, but it will do nothing"}


def status(ctx, tasks=_tasks) -> dict:
    s = _state(ctx)
    try:
        there = tasks("/Query", "/TN", TASK).returncode == 0
    except MosError:
        there = False
    runs = [dict(r) for r in ctx.db.execute("SELECT business_id,kind,started_at,ended_at,status,detail FROM runs ORDER BY started_at DESC,rowid DESC LIMIT 8")]
    beat = ctx.db.execute("SELECT value FROM meta WHERE key='heartbeat'").fetchone()
    out = {"switch": "ON" if s["on"] else "OFF", "every_day_at": s["time"] if s["on"] else None, "projects": s["projects"] or "all",
           "claude_step": "on: one drafting run a day, from your Claude plan's usage" if s["claude"] else "off: uses no Claude usage",
           "system_task": "present" if there else "none", "last_active": beat["value"] if beat else None, "recent": runs,
           "paused_projects": [b["id"] for b in ctx.db.execute("SELECT id FROM businesses") if _tripped(ctx, b["id"])]}
    if s["on"] and not there:
        out["problem"] = "the switch is on but the system scheduler has no task; run `schedule on` again"
    return out


# ---------- one run ----------

def _beat(ctx):
    ctx.db.execute("INSERT OR REPLACE INTO meta VALUES('heartbeat',?)", (iso(),))


def _tripped(ctx, bid: str) -> bool:
    last = [r["status"] for r in ctx.db.execute("SELECT status FROM runs WHERE business_id=? AND kind='daily' AND status<>'running' ORDER BY rowid DESC LIMIT ?", (bid, FAILS))]
    return len(last) == FAILS and all(x in ("failed", "crashed") for x in last)


def resume(ctx, bid: str) -> dict:
    """The owner looked at it; try this project again."""
    ctx.require_business(bid)
    with tx(ctx.db) as c:
        c.execute("INSERT INTO runs VALUES(?,?,'daily',?,?,'reset','owner resumed it')", ("run-" + uuid.uuid4().hex[:10], bid, iso(), iso()))
        audit.log(c, "operator", "schedule.resume", bid)
    return {"resumed": bid}


def _record(ctx, bid, kind: str, job) -> dict:
    """Start, finish and outcome are on file before and after, so a crash cannot look like a success."""
    rid = "run-" + uuid.uuid4().hex[:10]
    ctx.db.execute("INSERT INTO runs VALUES(?,?,?,?,NULL,'running',NULL)", (rid, bid, kind, iso()))
    _beat(ctx)
    try:
        detail, state = job(), "ok"
    except MosError as e:
        detail, state = str(e), "skipped" if "kill switch" in str(e) else "failed"
    except Exception as e:  # one project's surprise must not stop the others
        detail, state = f"{type(e).__name__}: {e}", "failed"
    detail = redact(detail if isinstance(detail, str) else json.dumps(detail))[:600]
    ctx.db.execute("UPDATE runs SET ended_at=?, status=?, detail=? WHERE id=?", (iso(), state, detail, rid))
    _beat(ctx)
    return {"project": bid, "kind": kind, "status": state, "detail": detail}


def _patient(fetcher, sleep):
    def go(*a):
        for wait in (*RETRIES, None):
            try:
                r = fetcher(*a)
                if r[0] < 500 or wait is None:
                    return r
            except MosError as e:
                if wait is None or "fetch failed" not in str(e):
                    raise
            sleep(wait)
    return go


def _done(ctx, bid, kind: str, days: int) -> bool:
    since = dt.datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=days - 1)
    r = ctx.db.execute("SELECT started_at FROM runs WHERE business_id IS ? AND kind=? AND status='ok' ORDER BY rowid DESC LIMIT 1", (bid, kind)).fetchone()
    return bool(r) and parse_time(r["started_at"]) >= since


def _daily(ctx, bid, fetcher, sleep) -> str:
    r = workspace.daily(ctx, bid, True, _patient(fetcher, sleep), sleep)
    if r["state"] != "verified":
        raise MosError("the daily brief did not pass its checks: " + "; ".join(r["blockers"])[:300])
    return f"{r['report']}: next, {r['next_action']}"


def _claude(ctx, bid: str) -> str:
    """One capped, unattended drafting turn on the owner's plan. No API key is passed, so it can never bill one."""
    from .creative import clean_env
    exe = shutil.which("claude")
    if not exe:
        raise MosError("Claude Code is not installed for the command line")
    safe = ("status", "route", "sources", "evidence", "evidence-add", "task-new", "task-advance", "handoff", "qa", "check", "experts", "claims", "claim-add", "voice", "posts-check", "metrics-report", "learn")
    calls = [f"{shell}({how} {c}:*)" for shell in ("Bash", "PowerShell") for how in ("python -m mos", f"{ctx.root.as_posix()}/{'mos.cmd' if sys.platform == 'win32' else 'mos.sh'}") for c in safe]
    at = "" if ctx.data == ctx.root else "/" + re.sub(r"^([A-Za-z]):", lambda m: "/" + m[1].lower(), ctx.data.as_posix())
    try:
        r = subprocess.run([exe, "-p", f"/marketing-os Scheduled run for {bid}. Nobody is watching. Read its newest daily report, do the one next action as a local draft, "
                            "and stop. Stage, send, post and spend nothing. If something is missing, write down what.",
                            "--max-turns", str(CLAUDE_TURNS), "--output-format", "json", "--allowedTools", "Read", "Grep", "Glob",
                            *calls,
                            f"Write({at}/workspaces/**)", f"Edit({at}/workspaces/**)", "--disallowedTools", f"Edit({at}/workspaces/*/approvals/**)", f"Write({at}/workspaces/*/business.toml)", f"Edit({at}/workspaces/*/business.toml)",
                            *(["--add-dir", str(ctx.data)] if at else [])],
                           cwd=ctx.root, env=clean_env(), capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=CLAUDE_MIN * 60)
    except subprocess.TimeoutExpired:
        raise MosError(f"stopped after {CLAUDE_MIN} minutes") from None
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise MosError(f"Claude did not answer: {(r.stderr or r.stdout).strip()[-200:]}") from None
    if out.get("is_error") or r.returncode:
        raise MosError(f"Claude stopped: {str(out.get('result') or out.get('subtype'))[:200]}")
    return str(out.get("result", ""))[:500]


def run(ctx, fetcher=fetch.get, sleep=time.sleep, claude=_claude, force: bool = False) -> dict:
    """What the scheduler starts. Checks the switch every time, does each thing at most once a day, and never lets one project stop another."""
    s = _state(ctx)
    if not s["on"] and not force:
        return {"ran": False, "why": "the schedule is off"}
    with tx(ctx.db) as c:
        beat = c.execute("SELECT value FROM meta WHERE key='heartbeat'").fetchone()
        busy = c.execute("SELECT 1 FROM runs WHERE status='running'").fetchone()
        if busy and beat and now() - parse_time(beat["value"]) < dt.timedelta(minutes=STALE_MIN):
            return {"ran": False, "why": "another run is still going"}
        c.execute("UPDATE runs SET status='crashed', ended_at=?, detail='stopped without finishing' WHERE status='running'", (iso(),))
        c.execute("INSERT OR REPLACE INTO meta VALUES('heartbeat',?)", (iso(),))
    everyone = [r["id"] for r in ctx.db.execute("SELECT id FROM businesses ORDER BY id")]
    did, today = [], []
    for bid in [b for b in everyone if not s["projects"] or b in s["projects"]]:
        if not _state(ctx)["on"] and not force:
            did.append({"project": bid, "kind": "daily", "status": "skipped", "detail": "switched off during the run"})
            break
        if _tripped(ctx, bid):
            did.append({"project": bid, "kind": "daily", "status": "paused", "detail": f"failed {FAILS} times in a row; fix it, then run: schedule resume {bid}"})
            continue
        if not _done(ctx, bid, "daily", 1):
            did.append(_record(ctx, bid, "daily", lambda: _daily(ctx, bid, fetcher, sleep)))
            today.append((did[-1]["status"], bid))
        if not _done(ctx, bid, "weekly", 7) and not kill.active(ctx, bid):
            did.append(_record(ctx, bid, "weekly", lambda: weekly(ctx, bid)["report"]))
    ready = [b for st, b in today if st == "ok"]
    if s["claude"] and ready and not ctx.db.execute("SELECT 1 FROM runs WHERE kind='claude' AND started_at>=?", (iso(now() - dt.timedelta(hours=20)),)).fetchone():
        last = {b: (ctx.db.execute("SELECT MAX(started_at) FROM runs WHERE kind='claude' AND business_id=?", (b,)).fetchone()[0] or "") for b in ready}
        bid = min(ready, key=lambda b: last[b])  # take turns
        did.append(_record(ctx, bid, "claude", lambda: claude(ctx, bid)))
    if not _done(ctx, None, "backup", 1):
        did.append(_record(ctx, None, "backup", lambda: backup.make(ctx)))
    waiting = ctx.db.execute("SELECT COUNT(*) FROM actions WHERE status='pending'").fetchone()[0]
    (ctx.data / "runtime" / "today.md").write_text(
        f"# Marketing OS, {dt.datetime.now():%A %d %B %Y, %H:%M}\n\n" + ("\n".join(f"- {x['project'] or 'everything'}, {x['kind']}: {x['status']}. {x['detail']}" for x in did)
        or "- nothing was due") + f"\n\nWaiting for your approval: {waiting}. Nothing was posted, sent or spent.\nTurn this off: mos schedule off\n", encoding="utf-8", newline="\n")
    return {"ran": True, "jobs": did, "summary": "runtime/today.md"}


# ---------- weekly report ----------

def weekly(ctx, bid: str) -> dict:
    kill.check(ctx, bid)
    ctx.require_business(bid)
    since = iso(now() - dt.timedelta(days=7))
    q = lambda sql: ctx.db.execute(sql, (bid, since)).fetchall()
    safe = lambda t: re.sub(r"[\[\]\r\n]", " ", str(t))
    numbers = measure.lines(ctx, bid) or ["[gap] insufficient data: no analytics have been imported"]
    learned = posting.learn(ctx, bid)
    posts = [f"[owner] {p}: " + (f"keep openings like: {safe(x['keep'])} ({safe(x['because'])})" if x.get("keep") else safe(x.get("because") or x["verdict"])) for p, x in learned.items() if isinstance(x, dict)] or ["[gap] no posts logged"]
    trying = [f"[proposal] {p}: next, test {x['test_next']}" for p, x in learned.items() if isinstance(x, dict) and x.get("test_next")]
    tests = [f"[observed] {x['id']} finished: {x['result']['verdict']}" + (f" ({'; '.join(x['result']['why'])})" if x["result"]["why"] else "") + f" (ev:{x['result']['evidence']})"
             if x["status"] == "decided" else f"[gap] {x['id']} is {x['status']}" for x in experiments.listing(ctx, bid)
             if x["status"] != "decided" or x["result"]["ended_at"] >= since]
    bad = [f"[owner] {r['type']} {r['status']}" for r in q("SELECT type,status FROM actions WHERE business_id=? AND updated_at>=? AND status IN ('rejected','failed','unknown_outcome','expired')")]
    bad += [f"[gap] scheduled {r['kind']} {r['status']}: {safe(r['detail'])[:160]}" for r in q("SELECT kind,status,detail FROM runs WHERE business_id=? AND started_at>=? AND status IN ('failed','crashed')")]
    stale = [e["id"] for e in workspace.evidence_state(ctx, bid) if e["state"] != "fresh"]
    ev = workspace.evidence_state(ctx, bid)
    gate = next(g for g in workspace.gates(ctx, bid, workspace.missing_context(ctx, bid), ev) if g[1] != "ready")  # the last gate is never "ready"
    pending = [f"[owner] {r['id']} {r['type']}" for r in ctx.db.execute("SELECT id,type FROM actions WHERE business_id=? AND status='pending'", (bid,))]
    lst = lambda xs, none: "\n".join(f"- {x}" for x in xs) or f"- {none}"
    text = (f"# Weekly report: {bid}\n\nWeek to {now():%Y-%m-%d}. Made without Claude, from files on this computer. A change is not proof of a cause.\n\n"
            f"## What changed\n{lst(numbers, '')}\n\n## What worked\n{lst(posts, '')}\n\n## Tests\n{lst(tests, 'none running')}\n\n"
            f"## What did not\n{lst(bad, 'nothing failed or was rejected')}\n- {len(stale)} pieces of evidence are out of date\n\n"
            f"## Next\n- [proposal] {gate[0]}: {gate[2]}\n" + "".join(f"- {x}\n" for x in trying) + f"\n## Waiting for you\n{lst(pending, 'nothing')}\n")
    problems = claims.check_text(text, claims.known(ctx, bid))
    if problems:
        raise MosError("the weekly report did not pass its checks: " + "; ".join(problems)[:300])
    out = ctx.ws(bid, "reports", f"weekly-{now():%Y-%m-%d}.md")
    out.write_text(text, encoding="utf-8", newline="\n")
    audit.log(ctx.db, "agent", "report.weekly", bid)
    return {"report": ctx.rel(bid, out)}


def main() -> int:
    """Started with no window, so everything worth knowing goes to a file."""
    from .core import Ctx, find_data, find_root
    log = find_data(find_root()) / "runtime" / "schedule.log"
    log.parent.mkdir(exist_ok=True)
    if log.is_file() and log.stat().st_size > 500_000:
        log.replace(log.with_suffix(".old.log"))
    try:
        ctx = Ctx()
        try:
            out, code = run(ctx), 0
        finally:
            ctx.close()
    except Exception as e:
        out, code = {"error": f"{type(e).__name__}: {e}"}, 1
    with open(log, "a", encoding="utf-8") as f:
        f.write(redact(f"{iso()} {json.dumps(out)}\n"))
    return code


if __name__ == "__main__":
    sys.exit(main())
