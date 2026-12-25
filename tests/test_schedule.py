"""Phase 5: the switch really switches, a failure stays contained, nothing leaves the machine, and a backup comes back."""
import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

from base import HTML, ROOT, Case, site
from mos import audit, backup, creative, kill, outreach, schedule, workspace
from mos.core import Ctx, MosError, iso, now


class Tasks:
    """Stands in for Windows Task Scheduler."""

    def __init__(self, refuse=()):
        self.there, self.calls, self.refuse, self.xml = False, [], refuse, None

    def __call__(self, verb, *a):
        self.calls.append(verb)
        if verb in self.refuse:
            return SimpleNamespace(returncode=1, stdout="", stderr="Access denied")
        if verb == "/Create":
            self.there, self.xml = True, Path(a[a.index("/XML") + 1]).read_text(encoding="utf-16")
        ok = self.there
        if verb == "/Delete":
            self.there = False
        return SimpleNamespace(returncode=0 if ok else 1, stdout="", stderr="")


class Cron(unittest.TestCase):
    """macOS and Linux. The owner's own cron jobs are never touched."""

    def setUp(self):
        self.table, self.fail = "0 1 * * * backup-my-photos\n", ""
        for p in (mock.patch.object(schedule.shutil, "which", return_value="crontab"), mock.patch.object(schedule.subprocess, "run", self.fake)):
            p.start()
            self.addCleanup(p.stop)

    def fake(self, args, input=None, **kw):
        if args[1] == "-l":
            return SimpleNamespace(returncode=1 if self.fail else 0, stdout="" if self.fail else self.table, stderr=self.fail)
        self.table = input
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def create(self, at="07:05"):
        with tempfile.TemporaryDirectory(prefix="with space ") as d:
            f = Path(d, "runtime", "schedule.xml")
            f.parent.mkdir()
            f.write_text(schedule.task_xml(Path(d), at), encoding="utf-16")
            return schedule._cron("/Create", "/TN", "x", "/XML", str(f), "/F")

    def test_adds_one_line_and_takes_only_that_line_away(self):
        self.assertEqual(schedule._cron("/Query").returncode, 1)
        for at in ("07:05", "18:30"):  # a second time replaces the first
            self.assertEqual(self.create(at).returncode, 0)
        lines = self.table.splitlines()
        self.assertEqual((len(lines), lines[0]), (2, "0 1 * * * backup-my-photos"))
        self.assertTrue(lines[1].startswith("30 18 * * * cd '"), lines[1])
        self.assertIn("-m mos.schedule", lines[1])
        self.assertEqual(schedule._cron("/Query").returncode, 0)
        schedule._cron("/Delete")
        self.assertEqual(self.table, "0 1 * * * backup-my-photos\n")

    def test_a_crontab_it_cannot_read_is_left_alone(self):
        self.fail = "permission denied"
        self.assertEqual(self.create().returncode, 1)
        self.assertEqual(self.table, "0 1 * * * backup-my-photos\n")

    def test_no_crontab_yet_is_an_empty_one(self):
        self.fail = "no crontab for me"
        self.assertEqual(self.create().returncode, 0)
        self.assertEqual(len(self.table.splitlines()), 1)


class Sched(Case):
    def setUp(self):
        super().setUp()
        self.onboard()
        self.t = Tasks()

    def on(self, **kw):
        return schedule.on(self.ctx, tasks=self.t, **kw)

    def run_(self, fetcher=None, **kw):
        return schedule.run(self.ctx, fetcher or site(), lambda s: None, **kw)

    def later(self, days=1):
        """Move every past run back, as if days had gone by."""
        for r in self.ctx.db.execute("SELECT id,started_at FROM runs").fetchall():
            self.ctx.db.execute("UPDATE runs SET started_at=? WHERE id=?", (iso(dt.datetime.fromisoformat(r["started_at"]) - dt.timedelta(days=days)), r["id"]))


class Switch(Sched):
    def test_off_until_switched_on(self):
        self.assertEqual(schedule.status(self.ctx, self.t)["switch"], "OFF")
        self.assertEqual(self.run_(), {"ran": False, "why": "the schedule is off"})
        self.assertEqual(self.ctx.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0], 0)

    def test_on_then_off(self):
        s = self.on(at="07:30")
        self.assertEqual((s["switch"], s["every_day_at"], s["system_task"]), ("ON", "07:30", "present"))
        self.assertIn("uses no Claude usage", s["claude_step"])
        self.assertTrue(self.run_()["ran"])
        s = schedule.off(self.ctx, self.t)
        self.assertEqual((s["switch"], s["system_task"], self.t.there), ("OFF", "removed", False))
        self.later()
        self.assertFalse(self.run_()["ran"])

    def test_off_wins_even_if_windows_keeps_the_task(self):
        self.on()
        self.t.refuse = ("/Delete",)
        self.assertIn("will do nothing", schedule.off(self.ctx, self.t)["system_task"])
        self.assertFalse(self.run_()["ran"])

    def test_windows_refusing_leaves_it_off(self):
        self.t.refuse = ("/Create",)
        with self.assertRaisesRegex(MosError, "Access denied"):
            self.on()
        self.assertEqual(schedule.status(self.ctx, self.t)["switch"], "OFF")
        for bad in ("8am", "24:00", "08:00</StartBoundary>"):
            with self.assertRaisesRegex(MosError, "08:00"):
                self.on(at=bad)
        with self.assertRaisesRegex(MosError, "unknown business"):
            self.on(projects=["ghost"])

    def test_the_task_has_no_special_rights(self):
        self.on()
        x = ElementTree.fromstring(self.t.xml.encode("utf-16"))
        get = lambda n: next(e.text for e in x.iter() if e.tag.endswith("}" + n))
        self.assertEqual((get("RunLevel"), get("LogonType"), get("WakeToRun"), get("StartWhenAvailable"), get("Arguments")),
                         ("LeastPrivilege", "InteractiveToken", "false", "true", "-m mos.schedule"))
        self.assertEqual(Path(get("WorkingDirectory")), self.ctx.root)

    def test_what_windows_starts_reads_the_switch(self):
        r = subprocess.run([sys.executable, "-m", "mos.schedule"], cwd=ROOT, env={**__import__("os").environ, "MOS_ROOT": str(self.tmp)}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("the schedule is off", (self.tmp / "runtime" / "schedule.log").read_text())


class Runs(Sched):
    def setUp(self):
        super().setUp()
        self.onboard("beta", "beta.com")
        self.on()

    def kinds(self, r):
        return [(x["project"], x["kind"], x["status"]) for x in r["jobs"]]

    def test_each_job_once_and_nothing_leaves(self):
        self.assertEqual(self.kinds(self.run_()), [("acme", "daily", "ok"), ("acme", "weekly", "ok"), ("beta", "daily", "ok"), ("beta", "weekly", "ok"), (None, "backup", "ok")])
        self.assertEqual(self.run_()["jobs"], [])
        self.later()
        self.assertEqual(self.kinds(self.run_()), [("acme", "daily", "ok"), ("beta", "daily", "ok"), (None, "backup", "ok")])
        self.assertEqual((self.sent(), self.ctx.db.execute("SELECT COUNT(*) FROM actions").fetchone()[0], self.ctx.db.execute("SELECT COUNT(*) FROM costs").fetchone()[0]), (0, 0, 0))
        self.assertIn("Nothing was posted", (self.tmp / "runtime" / "today.md").read_text())

    def test_one_project_failing_does_not_stop_the_other_and_is_paused_after_three(self):
        self.ctx.ws("acme", "context.md").unlink()
        for _ in range(schedule.FAILS):
            got = self.kinds(self.run_())
            self.assertIn(("acme", "daily", "failed"), got)
            self.assertIn(("beta", "daily", "ok"), got)
            self.later()
        self.assertIn(("acme", "daily", "paused"), self.kinds(self.run_()))
        self.assertEqual(schedule.status(self.ctx, self.t)["paused_projects"], ["acme"])
        self.later()
        schedule.resume(self.ctx, "acme")
        self.assertIn(("acme", "daily", "failed"), self.kinds(self.run_()))

    def test_kill_switch_stops_it_and_does_not_count_as_a_failure(self):
        kill.engage(self.ctx, "acme", "stop")
        for _ in range(4):
            got = self.kinds(self.run_())
            self.assertIn(("acme", "daily", "skipped"), got)
            self.assertNotIn("weekly", [k for p, k, _ in got if p == "acme"])
            self.later()

    def test_offline_is_retried_then_reported(self):
        waits, tries = [], []

        def down(*a):
            tries.append(a[0])
            raise MosError("fetch failed: offline")
        r = schedule.run(self.ctx, down, waits.append)
        self.assertEqual(waits[:2], list(schedule.RETRIES))
        self.assertEqual(self.kinds(r)[0], ("acme", "daily", "ok"))
        self.assertIn("offline", next((self.ctx.ws("acme", "reports")).glob("daily-*")).read_text())

    def test_overlap_and_crash(self):
        self.ctx.db.execute("INSERT INTO runs VALUES('r1','acme','daily',?,NULL,'running',NULL)", (iso(),))
        self.ctx.db.execute("INSERT OR REPLACE INTO meta VALUES('heartbeat',?)", (iso(),))
        self.assertEqual(self.run_()["why"], "another run is still going")
        self.ctx.db.execute("UPDATE meta SET value=? WHERE key='heartbeat'", (iso(now() - dt.timedelta(hours=2)),))
        self.assertTrue(self.run_()["ran"])
        self.assertEqual(self.ctx.db.execute("SELECT status FROM runs WHERE id='r1'").fetchone()[0], "crashed")

    def test_chosen_projects_only(self):
        self.on(projects=["beta"])
        self.assertEqual({p for p, _, _ in self.kinds(self.run_())}, {"beta", None})

    def test_claude_step_is_opt_in_once_a_day_and_takes_turns(self):
        used = []
        go = lambda: self.run_(claude=lambda c, b: used.append(b) or "drafted")
        go()
        self.assertEqual(used, [])
        self.later()
        self.on(claude=True)
        for _ in range(2):
            go()
        self.assertEqual(used, ["acme"])
        self.later()
        go()
        self.assertEqual(used, ["acme", "beta"])

    def test_claude_gets_no_key_and_no_way_to_act(self):
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-ant-secret"}), mock.patch.object(schedule.shutil, "which", return_value="claude"), \
                mock.patch.object(schedule.subprocess, "run", return_value=SimpleNamespace(stdout='{"result": "done"}', stderr="", returncode=0)) as r:
            self.assertEqual(schedule._claude(self.ctx, "acme"), "done")
        args, kw = r.call_args[0][0], r.call_args[1]
        self.assertNotIn("ANTHROPIC_API_KEY", kw["env"])
        self.assertEqual(kw["timeout"], schedule.CLAUDE_MIN * 60)
        allowed = " ".join(args[args.index("--allowedTools"):args.index("--disallowedTools")])
        for bad in ("approve", "execute", "stage", "owner", "kill", "reserve", "module", "schedule", "Bash(*", "mos:*"):
            self.assertNotIn(bad, allowed)
        self.assertNotIn("dangerously", " ".join(args))


class Weekly(Sched):
    def test_says_what_is_missing_and_passes_its_own_checks(self):
        t = self.ctx.ws("acme", schedule.weekly(self.ctx, "acme")["report"]).read_text()
        for x in ("## What changed", "no analytics have been imported", "no posts logged", "## Next", "Made without Claude"):
            self.assertIn(x, t)

    def test_reports_failures_and_what_waits(self):
        aid = workspace.stage_profile(self.ctx, "acme")
        self.ctx.db.execute("INSERT INTO runs VALUES('r1','acme','daily',?,?,'failed','[observed] 50% broke')", (iso(), iso()))
        t = self.ctx.ws("acme", schedule.weekly(self.ctx, "acme")["report"]).read_text()
        self.assertIn(f"{aid} profile.approve", t)
        self.assertIn("scheduled daily failed", t)


class Backup(Sched):
    def test_restores_to_an_identical_working_copy(self):
        big = self.ctx.ws("acme", "assets", "camp", "out")
        big.mkdir(parents=True)
        (big / "final.mp4").write_bytes(b"x")
        r = backup.make(self.ctx)
        to = self.tmp / "back"
        backup.restore(self.tmp / r["backup"], to)
        c = Ctx(to)
        try:
            self.assertEqual(workspace.missing_context(c, "acme"), workspace.missing_context(self.ctx, "acme"))
            self.assertEqual({e["state"] for e in workspace.evidence_state(c, "acme")}, {"fresh"})
            self.assertTrue(audit.verify(c.db)[0])
        finally:
            c.close()
        self.assertEqual((r["left_out"], (to / "workspaces/acme/assets/camp/out").exists()), (1, False))

    def test_never_overwrites_and_refuses_damage(self):
        f = self.tmp / backup.make(self.ctx)["backup"]
        with self.assertRaisesRegex(MosError, "empty or new"):
            backup.restore(f, self.tmp)

        def forge(change):
            g = self.tmp / "bad.zip"
            with zipfile.ZipFile(f) as a, zipfile.ZipFile(g, "w") as b:
                items = {n: a.read(n) for n in a.namelist()}
                change(items)
                for n, d in items.items():
                    b.writestr(n, d)
            return g
        m = lambda i: json.loads(i["manifest.json"])

        def climb(i):
            x = m(i)
            x["files"]["../evil.txt"] = "sha256:0"
            i["../evil.txt"], i["manifest.json"] = b"x", json.dumps(x)
        for change, why in ((lambda i: i.update({"workspaces/acme/context.md": b"changed"}), "damaged"), (lambda i: i.pop("workspaces/acme/context.md"), "do not match"),
                            (climb, "unsafe path"), (lambda i: i.pop("manifest.json"), "not a usable")):
            with self.assertRaisesRegex(MosError, why):
                backup.restore(forge(change), self.tmp / "nope")
        self.assertFalse((self.tmp / "evil.txt").exists())

    def test_a_damaged_audit_log_fails_the_backup(self):
        self.ctx.db.execute("DROP TRIGGER audit_no_update")
        self.ctx.db.execute("UPDATE audit_log SET actor='x' WHERE seq=1")
        with self.assertRaisesRegex(MosError, "audit log is broken"):
            backup.make(self.ctx)
        self.assertEqual(list((self.tmp / "runtime/backups").iterdir()), [])

    def test_keeps_the_newest_and_forgets_erased_people(self):
        d = self.tmp / "runtime/backups"
        d.mkdir(parents=True)
        for i in range(backup.KEEP + 3):
            (d / f"mos-20200101-0000{i:02d}.zip").write_bytes(b"old")
        backup.make(self.ctx)
        self.assertEqual(len(list(d.glob("*.zip"))), backup.KEEP)
        (self.ctx.ws("acme", "leads") / "p.txt").write_text("partner@somewhere.org")
        backup.make(self.ctx)
        (self.ctx.ws("acme", "leads") / "p.txt").unlink()
        backup.forget(self.ctx)
        left = list(d.glob("*.zip"))
        self.assertEqual(len(left), 1)
        with zipfile.ZipFile(left[0]) as z:
            self.assertNotIn("workspaces/acme/leads/p.txt", z.namelist())


if __name__ == "__main__":
    unittest.main()
