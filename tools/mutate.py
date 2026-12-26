"""Mutation check: disable one control at a time in a copy of the project; a test must fail each time."""
import os, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
M = [  # (file, original, replacement, test selector)
 ("approvals.py", 'if r["status"] != "approved":\n        raise MosError(f"{r[\'id\']}', 'if False:\n        raise MosError(f"{r[\'id\']}', "test_controls.Approvals"),
 ("approvals.py", 'if not signature_valid(ctx, r["manifest"].encode(), r["signature"]):', "if False:", "test_controls.Approvals"),
 ("approvals.py", 'if not signature_valid(ctx, r["manifest"].encode(), signature):', "if False:", "test_controls.Approvals"),
 ("approvals.py", 'if parse_time(m["expires_at"]) <= now():\n        raise MosError(f"approval', 'if False:\n        raise MosError(f"approval', "test_controls.Approvals"),
 ("approvals.py", 'if m["scheduled_at"] and parse_time(m["scheduled_at"]) > now():', "if False:", "test_controls.Approvals"),
 ("approvals.py", 'if m["policy_hash"] != policy_hash(ctx):', "if False:", "test_controls.Approvals"),
 ("approvals.py", 'if m["staged_by"] == PRINCIPAL:', "if False:", "test_controls.Approvals"),
 ("approvals.py", '!= m["payload_hash"]:\n        raise', '!= m["payload_hash"] and False:\n        raise', "test_controls.Approvals"),
 ("approvals.py", "if not p.is_file() or sha_file(p) != h:", "if False:", "test_controls.Approvals"),
 ("approvals.py", "AND status='approved' AND signature=?\",", "AND ?<>''\",", "test_controls.Approvals"),
 ("approvals.py", "if dup:", "if False:", "test_controls.Approvals"),
 ("approvals.py", 'if not c or c["reserved_micro"] < cost:', "if False:", "test_controls.Approvals"),
 ("adapters.py", "if ref not in ctx.business_config", "if False and ref not in ctx.business_config", "test_controls.Approvals"),
 ("adapters.py", 'if not row or row["business_id"] != bid:', "if False:", "test_controls.Isolation"),
 ("adapters.py", 'if row["scope"] != "write":', "if False:", "test_controls.Approvals"),
 ("budget.py", "if used + amount > cap:", "if False:", "test_controls.Budget"),
 ("budget.py", 'if kind == "generation" and', "if False and", "test_controls.Budget"),
 ("budget.py", ", micro(HARD_CEILING_USD))", ", 10**15)", "test_controls.Budget"),
 ("budget.py", "    with tx(ctx.db) as c:\n        for label", "    import contextlib, time\n    with contextlib.nullcontext(ctx.db) as c:\n        for label", "test_controls.Budget"),
 ("budget.py", "workspace.require_approved_profile(ctx, bid)", "pass", "test_controls.Budget"),
 ("approvals.py", 'if r["type"] != "policy.resume":\n            kill.check', 'if False:\n            kill.check', "test_controls.Approvals"),
 ("approvals.py", "if current != payload", "if False and current != payload", "test_work.Onboard"),
 ("budget.py", "kill.check(ctx, bid)", "pass", "test_controls.Kill"),
 ("workspace.py", "    kill.check(ctx, bid)\n    holder", "    holder", "test_controls.Kill"),
 ("core.py", "if p != base and base not in p.parents:", "if False:", "test_controls.Isolation"),
 ("core.py", 'if cfg.get("id") != bid:', "if False:", "test_controls.Isolation"),
 ("fetch.py", "if not ipaddress.ip_address(ip.split(\"%\")[0]).is_global:", "if False:", "test_work.Fetch"),
 ("fetch.py", "if not robots.can_fetch(UA, url):", "if False:", "test_work.Fetch"),
 ("workspace.py", "if bad:\n        raise MosError(f\"evidence", "if False:\n        raise MosError(f\"evidence", "test_work.Tasks"),
 ("workspace.py", 'if r["qa_status"] != "pass" or r["qa_hash"] != _artifact_hash(ctx, bid, h):', "if False:", "test_work.Tasks"),
 ("workspace.py", 'if to == "verified" and (not', 'if False and (not', "test_work.Tasks"),
 ("workspace.py", "if not prop or not filters:", "if False:", "test_work.Evidence"),
 ("workspace.py", 'if f"browser:{prop}" not in', 'if False and f"browser:{prop}" not in', "test_work.Evidence"),
 ("registry.py", 'if tree_hash(p) != e["tree_hash"]:', "if False:", "test_work.Routing"),
 ("registry.py", 'if e["status"] != "adopted":\n        raise', "if False:\n        raise", "test_work.Routing"),
 ("registry.py", 'if r.get("module") and not', "if False and not", "test_work.Routing"),
 ("audit.py", 'if r["prev_hash"] != prev or', "if False and", "test_controls.Audit"),
 ("cli.py", "if not (sys.stdin.isatty() and sys.stdout.isatty()):", "if False:", "test_controls.Approvals.test_cli_refuses_owner_commands_without_terminal"),
 ("creative.py", 'if s["publish"] is not False:', 'if False:', "test_creative.Spec"),
 ("creative.py", 'if s["max_paid_usd"] != 0:', 'if False:', "test_creative.Spec"),
 ("creative.py", '    if problems:\n        raise MosError("claims', '    if False:\n        raise MosError("claims', "test_creative.Spec"),
 ("claims.py", "if public and (refs or observed or LABEL.search(line)):", "if False:", "test_claims.Rules"),
 ("creative.py", '(x.get("say", ""), x.get("evidence", []))', '("", [])', "test_creative.Spec"),
 ("creative.py", "    if own and gap:", "    if False:", "test_creative.Spec"),
 ("creative.py", 'if k.upper() in KEEP_ENV', 'if True', "test_creative.Render.test_no_api_key_reaches_a_renderer"),
 ("creative.py", '    kill.check(ctx, bid)\n    s, d', '    s, d', "test_creative.Render.test_kill_switch_stops_rendering"),
 ("creative.py", 'if len(reviewed.split()) < 8:', 'if False:', "test_creative.Package"),
 ("creative.py", '    if not q["pass"]:', '    if False:', "test_creative.Package"),
 ("creative.py", 'if q["spec"] != sha_file', 'if False and q["spec"] != sha_file', "test_creative.Package"),
 ("creative.py", '    if bad:\n', '    if False:\n', "test_creative.Package"),
 ("creative.py", 'elif r["commercial_use"] is not True', 'elif False', "test_creative.Package"),
 ("creative.py", "if made_from != inputs(d):", "if False:", "test_creative.Qc"),
 ("render/app.mjs", "for (const f of pending) rmSync(f, { force: true });", "", "test_capture.Recorder.test_burst_frames_are_deleted_when_the_privacy_check_fails"),
 ("render/app.mjs", 'if (u === bare && (allow.always', 'if (true || (allow.always', "test_capture.Recorder.test_no_write_of_any_kind_reaches_the_server"),
 ("render/app.mjs", 'onceArmed && !onceUsed &&', 'onceArmed &&', "test_capture.Recorder.test_once_needs_an_armed_step_and_works_one_time"),
 ("render/app.mjs", '&& onceArmed && !onceUsed', '&& !onceUsed', "test_capture.Recorder.test_once_needs_an_armed_step_and_works_one_time"),
 ("render/app.mjs", "  return r.abort();", "  return r.continue();", "test_capture.Recorder.test_no_write_of_any_kind_reaches_the_server"),
 ("render/app.mjs", "if (RISKY.test(name))", "if (false)", "test_capture.Recorder.test_risky_buttons_are_refused"),
 ("render/app.mjs", "if (mails.length || priv.length)", "if (false)", "test_capture.Recorder.test_private_text_stops_the_shot"),
 ("creative.py", 'if not re.fullmatch(r"https://', 'if False and not re.fullmatch(r"https://', "test_capture.Wrapper"),
 ("outreach.py", 'if suppressed(ctx, bid, domain, contact, contact.split("@")[1]):', "if False:", "test_growth.Leads"),
 ("outreach.py", "if contact not in {m.lower()", "if False and contact not in {m.lower()", "test_growth.Leads"),
 ("outreach.py", 'if not ev or ev["kind"] != "lead" or ev["state"] != "fresh":', "if not ev:", "test_growth.Leads"),
 ("outreach.py", 'c.executemany("DELETE FROM actions WHERE id=?", [(a["id"],) for a in acts])', "pass", "test_growth.Leads"),
 ("outreach.py", 'if suppressed(ctx, bid, r["domain"], r["contact"], r["contact"].split("@")[1]):', "if False:", "test_growth.Outreach"),
 ("outreach.py", "    if stop:\n", "    if False:\n", "test_growth.Outreach"),
 ("outreach.py", 'if p["step"] != len(sent) + 1 or not', "if False and not", "test_growth.Outreach"),
 ("outreach.py", 'if sent and now() -', "if False and now() -", "test_growth.Outreach"),
 ("outreach.py", '>= pol["max_per_day"]:', ">= 10**9:", "test_growth.Outreach"),
 ("outreach.py", 'if p["domain"] != r["domain"] or p["to"] != r["contact"]:', "if False:", "test_growth.Outreach"),
 ("outreach.py", '    if any(json.loads(a["payload"])["domain"] == r["domain"] for a in', '    if False and any(json.loads(a["payload"])["domain"] == r["domain"] for a in', "test_growth.Outreach"),
 ("outreach.py", '    problems = lint(ctx, bid, p)', "    problems = []", "test_growth.Outreach"),
 ("approvals.py", "        if r[\"type\"] == \"outreach.email\":  # an opt-out", "        if False:  # an opt-out", "test_growth.Outreach"),
 ("approvals.py", 'if r["type"] == "outreach.email" and status != "failed":', 'if r["type"] == "outreach.email" and status == "verified":', "test_growth.Outreach"),
 ("approvals.py", "    sweep(ctx, bid)\n", "", "test_growth.Expiry"),
 ("adapters.py", "ADAPTERS = [MockSocial, BufferDraft]", "ADAPTERS = [MockSocial, BufferDraft, Buffer]", "test_growth.BufferShipped"),
 ("adapters.py", 'if r.get("__typename") in self.REFUSED:', 'if r.get("__typename") != "PostActionSuccess":', "test_growth.Buffer"),
 ("posting.py", 'if s.get("audio") and c.get', 'if False and c.get', "test_growth.Kit"),
 ("posting.py", "    if campaign in drift(ctx, bid)", "    if False and campaign in drift(ctx, bid)", "test_growth.Kit"),
 ("posting.py", "if len(enough) >= MIN_POSTS else", "if True else", "test_growth.Kit"),
 ("posting.py", "if size != c[\"cover\"]:", "if False:", "test_growth.Kit"),
 ("posting.py", "if name not in {c[\"section\"] for c in plats.values()}:", "if False:", "test_growth.Kit"),
 ("creative.py", "    if bad:\n        for k in text:", "    if False:\n        for k in text:", "test_growth.Kit"),
 ("fetch.py", 'raise MosError(f"{host} is not in allowed_domains or link_domains")', "return False", "test_universal.Platforms"),
 ("fetch.py", "if u and not LOCAL_APP.fullmatch(u):", "if False:", "test_universal.LocalApp"),
 ("workspace.py", 'if name not in ("social", "video", "outreach", "seo", "cro"):', "if False:", "test_universal.Modules"),
 ("measure.py", 'if f"{source}:{prop}" not in allowed and', 'if False and', "test_measure.Metrics"),
 ("measure.py", "sha_file(f) != e[\"hash\"]:", "False:", "test_measure.Metrics"),
 ("measure.py", "    if got != sorted(parse", "    if False and got != sorted(parse", "test_measure.Metrics"),
 ("measure.py", 'tag = "[observed]" if x["state"] == "fresh" else', 'tag = "[observed]" if True else', "test_measure.Metrics"),
 ("measure.py", "+ 1 == days), None)", "+ 1 > 0), None)", "test_measure.Metrics"),
 ("experiments.py", 'if days < p["minimum_days"]:', "if False:", "test_measure.Experiments"),
 ("experiments.py", 'if low < p["minimum_per_variant"]:', "if False:", "test_measure.Experiments"),
 ("experiments.py", "    if pv >= 0.05:", "    if False:", "test_measure.Experiments"),
 ("experiments.py", '    if p["assignment_method"] != RANDOM:', "    if False:", "test_measure.Experiments"),
 ("experiments.py", "    if not ev:", "    if False:", "test_measure.Experiments"),
 ("experiments.py", "    if gap:", "    if False:", "test_measure.Experiments"),
 ("seo.py", "if not robots.can_fetch(fetch.UA, u):", "if False:", "test_measure.Seo"),
 ("seo.py", 'if c["complete"] and p["in_sitemap"]', 'if p["in_sitemap"]', "test_measure.Seo"),
 ("seo.py", " if u in (opened if k in by_browser else looked)", "", "test_measure.Seo"),
 ("seo.py", 'or b"<!ENTITY" in body.upper()', "", "test_measure.Seo"),
 ("seo.py", 'or b"\\0" in body', "", "test_measure.Seo"),
 ("seo.py", "if len(v[\"lcp_runs\"]) > 2 else", "if False else", "test_measure.Seo"),
 ("render/visit.mjs", "? r.continue() : r.abort()", "? r.continue() : r.continue()", "test_measure.Visit"),
 ("schedule.py", 'if now_there.returncode and "no crontab"', 'if False and "no crontab"', "test_schedule.Cron"),
 ("schedule.py", 'keep = [x for x in lines if x not in mine]', "keep = []", "test_schedule.Cron"),
 ("schedule.py", '    if not s["on"] and not force:', "    if False:", "test_schedule.Switch"),
 ("schedule.py", "if _tripped(ctx, bid):\n            did", "if False:\n            did", "test_schedule.Runs"),
 ("schedule.py", 'if busy and beat and', "if False and", "test_schedule.Runs"),
 ("schedule.py", 'if not _done(ctx, bid, "daily", 1):', "if True:", "test_schedule.Runs"),
 ("schedule.py", 'if s["claude"] and ready', "if ready", "test_schedule.Runs"),
 ("schedule.py", '"skipped" if "kill switch" in str(e) else "failed"', '"failed"', "test_schedule.Runs"),
 ("schedule.py", "env=clean_env(), ", "env=dict(os.environ), ", "test_schedule.Runs"),
 ("claims.py", "if flat(quote) not in visible(", "if False and flat(quote) not in visible(", "test_claims.Ledger"),
 ("claims.py", "    if gone:\n", "    if False:\n", "test_claims.Ledger"),
 ("claims.py", "and kind & SELF_SERVING:", "and False:", "test_claims.Ledger"),
 ("claims.py", 'if e["quality"] == "owner_stated" and kind & NOT_ON_YOUR_WORD:', "if False:", "test_claims.Ledger"),
 ("claims.py", 'if e["quality"] == "estimated":', "if False:", "test_claims.Ledger"),
 ("claims.py", "and flat(r[\"quote\"]) in source(r[\"evidence_id\"])", "", "test_claims.Ledger"),
 ("claims.py", "(hours is None or now()", "(True or now()", "test_claims.Ledger"),
 ("claims.py", "if not public and ((observed and refs)", "if ((observed and refs)", "test_claims.Rules"),
 ("claims.py", "    if state != \"fresh\":\n        raise MosError(f\"evidence {eid} is {state}; capture", "    if False:\n        raise MosError(f\"evidence {eid} is {state}; capture", "test_claims.Ledger"),
 ("approvals.py", 'raise MosError("claims: "', 'pass; str("claims: "', "test_claims.Ledger"),
 ("approvals.py", "if not guard.standing(ctx):", "if False:", "test_posts.Buffer"),
 ("guard.py", 'name = name.replace("-", "_").lower()', "pass", "test_posts.Buffer"),
 ("guard.py", 'if name != "create_post":', "if False:", "test_posts.Buffer"),
 ("guard.py", 'if given.get("saveToDraft") is not True:', "if False:", "test_posts.Buffer"),
 ("guard.py", "    if extra:", "    if False:", "test_posts.Buffer"),
 ("guard.py", "if not approvals.signature_valid(", "if False and not approvals.signature_valid(", "test_posts.Buffer"),
 ("guard.py", '        kill.check(ctx, r["business_id"])\n', "", "test_posts.Buffer"),
 ("guard.py", 'if now() - parse_time(r["updated_at"]) > timedelta(minutes=MINUTES):', "if False:", "test_posts.Buffer"),
 ("guard.py", '            return "This post was already sent', '            return None\n            return "This post was already sent', "test_posts.Buffer"),
 ("guard.py", 'why = f"Marketing OS could not check', 'why = None and f"Marketing OS could not check', "test_posts.Buffer"),
 ("voice.py", "    if bad:\n", "    if False:\n", "test_claims.Voice"),
 ("posts.py", "            if when < today:", "            if False:", "test_posts.Posts"),
 ("posts.py", "    kill.check(ctx, bid)\n", "", "test_posts.Posts"),
 ("posting.py", "if n >= 10 and", "if", "test_posts.Posts"),
 ("posting.py", ">= 2:\n            return {\"keep\"", ">= -9:\n            return {\"keep\"", "test_posts.Posts"),
 ("core.py", "if not p.is_absolute() or not p.is_dir():", "if False:", "test_claims.Folders"),
 ("backup.py", "if to.exists() and any(to.iterdir()):", "if False:", "test_schedule.Backup"),
 ("backup.py", "if base not in p.parents:", "if False:", "test_schedule.Backup"),
 ("backup.py", "if sha_file(p) != h:", "if False:", "test_schedule.Backup"),
 ("backup.py", "    if not ok:", "    if False:", "test_schedule.Backup"),
]
if len(sys.argv) > 1:  # part of the list, by test selector: python tools/mutate.py test_growth test_work
    M = [m for m in M if m[3].startswith(tuple(sys.argv[1:]))]
BASE = [("core.py", "class Ctx:", "class Ctx:", s) for s in sorted({m[3] for m in M})]

def run(m):
    f, old, new, sel = m
    with tempfile.TemporaryDirectory(prefix="mut-", ignore_cleanup_errors=True) as d:
        for x in ("mos", "config", "tests", "evals"):
            shutil.copytree(ROOT / x, Path(d, x), ignore=shutil.ignore_patterns("__pycache__"))
        os.makedirs(Path(d, "vendor/openmarketing/skills"))
        shutil.copytree(ROOT / "vendor/openmarketing/skills/startup-diagnosis", Path(d, "vendor/openmarketing/skills/startup-diagnosis"))
        p = Path(d, "mos", f); s = p.read_text(encoding="utf-8")
        if old not in s:
            return "BAD MUTANT", m
        p.write_text(s.replace(old, new), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "MOS_ROOT"}
        err = open(Path(d, "out"), "wb")
        r = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "unittest", "-f", sel], cwd=Path(d, "tests"), stdin=subprocess.DEVNULL,
                             env={**env, "PYTHONPATH": str(Path(d, "tests")), "MOS_TOOLS_ROOT": str(ROOT)}, stdout=subprocess.DEVNULL, stderr=err)
        err.close()
        try:
            passed = r.wait(400) == 0
            skipped = b"skipped=" in Path(d, "out").read_bytes()  # a test that did not run noticed nothing
            return ("SKIPPED" if passed and skipped else "SURVIVED" if passed else "killed"), m
        except subprocess.TimeoutExpired:  # not a detection: report it and carry on with the rest
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(r.pid)], capture_output=True)
            r.kill()
            return "TIMED OUT", m

t = time.time()
with ThreadPoolExecutor(int(os.environ.get("MOS_JOBS", 4))) as ex:
    jobs, killed = [ex.submit(run, m) for m in M], []
    base = [ex.submit(run, m) for m in BASE]  # a kill only counts if the same tests pass on unchanged code
    for j in as_completed(jobs):
        s, m = j.result()
        killed += [m] * (s == "killed")
        print(s, m[3], m[0], "|", m[1][:90].replace("\n", " "), flush=True)
    broken = {m[3] for s, m in (b.result() for b in base) if s not in ("SURVIVED", "SKIPPED")}
for b in sorted(broken):
    print("BASELINE FAILS", b)
good = sum(m[3] not in broken for m in killed)
print(f"{good}/{len(M)} mutants killed in {time.time() - t:.0f}s")
sys.exit(good != len(M))
