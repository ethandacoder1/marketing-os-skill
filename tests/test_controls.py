"""Approvals, budget, kill switch, audit, isolation. Each test tries to get past a control."""
import datetime as dt
import json
import multiprocessing
import os
import sqlite3
import subprocess
import sys
from unittest import mock

from base import ROOT, Case, adapters, approvals, now, workspace
from mos import audit, budget, kill
from mos.core import Ctx, MosError, iso


def _race_execute(root, aid, q):
    ctx = Ctx(root)
    try:
        q.put(approvals.execute(ctx, "acme", aid)["status"])
    except Exception as e:
        q.put(f"refused: {e}")
    finally:
        ctx.close()


def _race_reserve(root, bid, q):
    ctx = Ctx(root)
    try:
        budget.reserve(ctx, bid, "test", "api", 1)
        q.put(1)
    except MosError:
        q.put(0)
    finally:
        ctx.close()


def race(fn, argsets):
    c = multiprocessing.get_context("spawn")
    q = c.Queue()
    ps = [c.Process(target=fn, args=(*a, q)) for a in argsets]
    [p.start() for p in ps]
    out = [q.get(timeout=60) for _ in ps]
    [p.join() for p in ps]
    return out


class Approvals(Case):
    def setUp(self):
        super().setUp()
        self.ready()

    def refuse(self, pattern, aid, bid="acme"):
        before = self.sent()
        with self.assertRaisesRegex(MosError, pattern):
            approvals.execute(self.ctx, bid, aid)
        self.assertEqual(self.sent(), before)

    def test_happy_path_executes_once(self):
        a = self.post()
        self.sign("acme", a)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "verified")
        self.assertEqual(self.sent(), 1)
        self.refuse("only an approved action", a)  # replay

    def test_unapproved_is_refused(self):
        self.refuse("only an approved action", self.post())

    def test_forged_status_without_signature(self):
        a = self.post()
        self.ctx.db.execute("UPDATE actions SET status='approved' WHERE id=?", (a,))
        self.refuse("signature invalid", a)

    def test_signature_from_another_key(self):
        a, other = self.post(), self.tmp / "other"
        subprocess.run([approvals.ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-f", str(other)], check=True)
        with self.assertRaisesRegex(MosError, "pinned owner key"):
            self.sign("acme", a, other)

    def test_signature_reused_on_another_action(self):
        a, b = self.post(), self.post(text="something else")
        sig = approvals.sign(approvals.get(self.ctx, "acme", a)["manifest"].encode(), self.key)
        with self.assertRaisesRegex(MosError, "this exact manifest"):
            approvals.record_approval(self.ctx, "acme", b, sig)

    def test_owner_key_cannot_be_replaced(self):
        with self.assertRaisesRegex(MosError, "already pinned"):
            approvals.pin_owner(self.ctx, (self.tmp / "k.pub").read_text())

    def test_manifest_and_payload_are_immutable(self):
        a = self.post()
        for col in ("payload", "manifest", "business_id", "staged_by"):
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                self.ctx.db.execute(f"UPDATE actions SET {col}='x' WHERE id=?", (a,))

    def test_payload_swapped_after_approval(self):
        a = self.post()
        self.sign("acme", a)
        self.ctx.db.execute("DROP TRIGGER manifest_immutable")  # an attacker with database access
        self.ctx.db.execute("UPDATE actions SET payload=? WHERE id=?", ('{"text":"evil"}', a))
        self.refuse("does not match the approved hash", a)

    def test_manifest_swapped_after_approval(self):
        a = self.post()
        self.sign("acme", a)
        self.ctx.db.execute("DROP TRIGGER manifest_immutable")
        m = json.loads(approvals.get(self.ctx, "acme", a)["manifest"])
        m["account_id"] = "acct-2"
        self.ctx.db.execute("UPDATE actions SET manifest=? WHERE id=?", (json.dumps(m), a))
        self.refuse("signature invalid", a)

    def test_asset_changed_after_approval(self):
        f = self.ctx.ws("acme", "assets", "a.png")
        f.write_bytes(b"one")
        a = approvals.stage(self.ctx, "acme", "social.publish", "acct-1", {"text": "x"}, ["assets/a.png"])
        self.sign("acme", a)
        f.write_bytes(b"two")
        self.refuse("asset changed", a)

    def test_expired(self):
        a = self.post()
        self.sign("acme", a)
        with mock.patch.object(approvals, "now", lambda: now() + dt.timedelta(hours=73)):
            self.refuse("expired", a)

    def test_not_due_yet(self):
        a = approvals.stage(self.ctx, "acme", "social.publish", "acct-1", {"text": "x"}, None, iso(now() + dt.timedelta(hours=1)))
        self.sign("acme", a)
        self.refuse("not due", a)

    def test_naive_schedule_time_rejected(self):
        with self.assertRaisesRegex(MosError, "UTC offset"):
            approvals.stage(self.ctx, "acme", "social.publish", "acct-1", {"text": "x"}, None, "2026-12-02T09:00:00")

    def test_policy_changed(self):
        a = self.post()
        self.sign("acme", a)
        f = self.tmp / "config" / "policy.toml"
        f.write_text(f.read_text() + "\n# edited\n")
        self.refuse("policy changed", a)

    def test_profile_changed(self):
        a = self.post()
        self.sign("acme", a)
        self.edit("acme", "seo = false", "seo = true")
        self.refuse("changed_since_approval", a)

    def test_wrong_account(self):
        with self.assertRaisesRegex(MosError, "not in allowed_accounts"):
            self.post(account="acct-999")

    def test_read_only_account_cannot_write(self):
        self.edit("acme", '["mock:acct-1"]', '["mock:acct-1", "mock:ro"]')
        adapters.add_account(self.ctx, "acme", "mock", "ro", "read")
        self.approve_profile()
        with self.assertRaisesRegex(MosError, "read-only"):
            self.post(account="ro")

    def test_self_approval(self):
        with self.assertRaises(MosError):
            a = approvals.stage(self.ctx, "acme", "social.publish", "acct-1", {"text": "x"}, staged_by="owner")
            self.sign("acme", a)
            approvals.execute(self.ctx, "acme", a)
        self.assertEqual(self.sent(), 0)

    def test_rejection_prevents_execution(self):
        a = self.post()
        self.sign("acme", a)
        approvals.reject(self.ctx, "acme", a, "no")
        self.refuse("rejected", a)

    def test_unknown_outcome_never_retried_or_restaged(self):
        a = self.post(simulate="timeout")
        self.sign("acme", a)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "unknown_outcome")
        self.refuse("unknown_outcome", a)
        with self.assertRaisesRegex(MosError, "duplicate"):
            self.post(simulate="timeout")
        self.assertEqual(self.sent(), 1)

    def test_definite_failure_is_distinct(self):
        a = self.post(simulate="reject")
        self.sign("acme", a)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "failed")

    def test_duplicate_payload_refused(self):
        self.post()
        with self.assertRaisesRegex(MosError, "duplicate"):
            self.post()

    def test_concurrent_executors_send_once(self):
        a = self.post()
        self.sign("acme", a)
        out = race(_race_execute, [(self.tmp, a)] * 4)
        self.assertEqual(out.count("verified"), 1, out)
        self.assertEqual(self.sent(), 1)

    def test_claim_rechecks_status_after_preflight(self):
        a, real = self.post(), approvals.preflight
        self.sign("acme", a)

        def slow(ctx, bid, r):  # another process wins between our check and our claim
            m = real(ctx, bid, r)
            ctx.db.execute("UPDATE actions SET status='executing' WHERE id=?", (a,))
            return m
        with mock.patch.object(approvals, "preflight", slow):
            self.refuse("claimed or changed", a)

    def test_kill_between_preflight_and_claim(self):
        a, real = self.post(), approvals.preflight
        self.sign("acme", a)

        def slow(ctx, bid, r):
            m = real(ctx, bid, r)
            ctx.db.execute("INSERT INTO kill VALUES('acme','late','t')")
            return m
        with mock.patch.object(approvals, "preflight", slow):
            self.refuse("kill switch", a)

    def test_paid_action_needs_reservation(self):
        a = approvals.stage(self.ctx, "acme", "social.publish", "acct-1", {"text": "x"}, max_cost_usd=1, reservation="r-none")
        self.sign("acme", a)
        self.refuse("no open budget reservation", a)

    def test_unsupported_action_has_no_adapter(self):
        for t in ("email.send", "github.merge", "ads.spend"):
            with self.assertRaisesRegex(MosError, "no adapter"):
                approvals.stage(self.ctx, "acme", t, "x", {})

    def test_cli_refuses_owner_commands_without_terminal(self):
        env = {**os.environ, "MOS_ROOT": str(self.tmp), "MOS_OWNER_DIR": str(self.tmp / "od")}
        a = self.post()
        for args in (["approve", "acme", a], ["owner-init"]):
            r = subprocess.run([sys.executable, "-m", "mos", *args], cwd=ROOT, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 1)
            self.assertIn("interactive terminal", r.stdout)
        self.assertEqual(approvals.get(self.ctx, "acme", a)["status"], "pending")

    def test_unprotected_key_is_detected(self):
        self.assertFalse(approvals.key_is_protected(self.key))
        k2 = self.tmp / "k2"
        subprocess.run([approvals.ssh_keygen(), "-q", "-t", "ed25519", "-N", "test-only-pass", "-f", str(k2)], check=True)
        self.assertTrue(approvals.key_is_protected(k2))

    def test_task_follows_action(self):
        t = workspace.new_task(self.ctx, "acme", "post", external=True)
        a = approvals.stage(self.ctx, "acme", "social.publish", "acct-1", {"text": "t"}, task_id=t)
        self.sign("acme", a)
        self.assertEqual(workspace.task(self.ctx, "acme", t)["state"], "approved")
        approvals.execute(self.ctx, "acme", a)
        self.assertEqual(workspace.task(self.ctx, "acme", t)["state"], "verified")


class Kill(Case):
    def setUp(self):
        super().setUp()
        self.ready()

    def test_kill_cancels_and_blocks_everything(self):
        a, b = self.post(), self.post(text="two")
        self.sign("acme", a)
        self.assertEqual(kill.engage(self.ctx, "acme", "stop"), 2)
        for f in (lambda: approvals.execute(self.ctx, "acme", a), lambda: self.post(text="three"),
                  lambda: budget.reserve(self.ctx, "acme", "test", "api", 1), lambda: workspace.new_task(self.ctx, "acme", "x"),
                  lambda: workspace.daily(self.ctx, "acme", False)):
            with self.assertRaises(MosError):
                f()
        self.assertEqual(self.sent(), 0)

    def test_daily_run_under_kill_touches_nothing(self):
        kill.engage(self.ctx, "acme", "stop")
        calls = []
        with self.assertRaisesRegex(MosError, "kill switch"):
            workspace.daily(self.ctx, "acme", fetcher=lambda *a: calls.append(a) or (404, "", "", b""), sleep=lambda s: None)
        self.assertEqual(calls, [])

    def test_global_kill_covers_every_business(self):
        kill.engage(self.ctx, "global", "stop")
        with self.assertRaisesRegex(MosError, "kill switch"):
            self.post()

    def test_resume_needs_owner_signature_and_does_not_revive(self):
        a = self.post()
        self.sign("acme", a)
        kill.engage(self.ctx, "acme", "stop")
        r = approvals.stage(self.ctx, "acme", "policy.resume", "local", {"scope": "acme"})
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", r)
        self.assertTrue(kill.active(self.ctx, "acme"))
        self.sign("acme", r)
        approvals.execute(self.ctx, "acme", r)
        self.assertIsNone(kill.active(self.ctx, "acme"))
        with self.assertRaisesRegex(MosError, "canceled"):
            approvals.execute(self.ctx, "acme", a)


class Budget(Case):
    def test_workspace_cap(self):
        self.ready(budget=3)
        budget.reserve(self.ctx, "acme", "test", "api", 3)
        with self.assertRaisesRegex(MosError, "workspace budget"):
            budget.reserve(self.ctx, "acme", "test", "api", "0.000001")

    def test_global_cap_spans_businesses(self):
        self.ready("acme", budget=25)
        self.ready("beta", "beta-site.com", budget=25, account="b-1")
        budget.reserve(self.ctx, "acme", "test", "api", 20)
        with self.assertRaisesRegex(MosError, "global budget"):
            budget.reserve(self.ctx, "beta", "test", "api", 6)

    def test_config_cannot_raise_the_ceiling(self):
        f = self.tmp / "config" / "policy.toml"
        f.write_text(f.read_text().replace("global_monthly_usd = 25", "global_monthly_usd = 9000"))
        self.ctx.close()
        self.ctx = Ctx(self.tmp)
        self.ready(budget=9000)
        with self.assertRaisesRegex(MosError, "global budget"):
            budget.reserve(self.ctx, "acme", "test", "api", 26)

    def test_parallel_reservations_never_exceed_cap(self):
        self.ready(budget=3)
        self.assertEqual(sum(race(_race_reserve, [(self.tmp, "acme")] * 6)), 3)
        self.assertEqual(budget.committed(self.ctx.db), 3_000_000)

    def test_cap_check_and_insert_share_one_write_lock(self):
        self.ready()
        real, seen = budget.committed, []

        def spy(c, bid=None):
            seen.append(c.in_transaction)
            return real(c, bid)
        with mock.patch.object(budget, "committed", spy):
            budget.reserve(self.ctx, "acme", "test", "api", 1)
        self.assertTrue(seen and all(seen))

    def test_generation_pauses_at_90_but_api_continues(self):
        self.ready(budget=10)
        budget.reserve(self.ctx, "acme", "test", "api", 9)
        with self.assertRaisesRegex(MosError, "paused"):
            budget.reserve(self.ctx, "acme", "test", "gen", "0.1")
        budget.reserve(self.ctx, "acme", "test", "api", "0.1")

    def test_alert_at_70(self):
        self.ready(budget=10)
        self.assertFalse(budget.reserve(self.ctx, "acme", "test", "api", 6)["alert"])
        self.assertTrue(budget.reserve(self.ctx, "acme", "test", "api", 1)["alert"])

    def test_bad_amounts(self):
        self.ready()
        for v in ("-1", "NaN", "Infinity", "0", "abc"):
            with self.assertRaises(MosError, msg=v):
                budget.reserve(self.ctx, "acme", "test", "api", v)

    def test_prices_fail_closed(self):
        for extra, why in (({"verified_at": None}, "never verified"), ({"verified_at": "2020-01-01"}, "stale"),
                           ({"verified_at": "2999-01-01"}, "stale"), ({"enabled": False}, "not enabled")):
            self.prices({"test/api": ("1", "api")}, **extra)
            with self.assertRaisesRegex(MosError, why):
                budget.quote(self.ctx, "test", "api", 1)
        with self.assertRaisesRegex(MosError, "no price"):
            budget.quote(self.ctx, "test", "other", 1)

    def test_shipped_price_file_refuses_everything(self):
        shipped = json.loads((ROOT / "config" / "provider_prices.json").read_text())["prices"]
        (self.tmp / "config" / "provider_prices.json").write_text(json.dumps({"prices": shipped}))
        for k in shipped:
            with self.assertRaises(MosError):
                budget.quote(self.ctx, *k.split("/"), 1)

    def test_enabling_a_price_reopens_owner_approval(self):
        self.ready()
        self.prices({"test/api": ("0.01", "api"), "new/svc": ("1", "api")})
        with self.assertRaisesRegex(MosError, "changed_since_approval"):
            budget.reserve(self.ctx, "acme", "new", "svc", 1)

    def test_raising_workspace_budget_reopens_owner_approval(self):
        self.ready(budget=1)
        self.edit("acme", "monthly_budget_usd = 1 ", "monthly_budget_usd = 20 ")
        with self.assertRaisesRegex(MosError, "changed_since_approval"):
            budget.reserve(self.ctx, "acme", "test", "api", 5)

    def test_unapproved_profile_cannot_spend(self):
        self.onboard()
        with self.assertRaisesRegex(MosError, "draft"):
            budget.reserve(self.ctx, "acme", "test", "api", 1)

    def test_retry_allowance_is_reserved(self):
        self.prices({"test/api": ("1", "api")}, retry_allowance=2)
        self.assertEqual(budget.quote(self.ctx, "test", "api", 1)[0], 3_000_000)

    def test_settlement(self):
        self.ready()
        r = budget.reserve(self.ctx, "acme", "test", "api", 2)["reservation"]
        with self.assertRaisesRegex(MosError, "receipt"):
            budget.reconcile(self.ctx, "acme", r, "1.5", " ")
        budget.reconcile(self.ctx, "acme", r, "1.5", "inv-1")
        self.assertEqual(budget.committed(self.ctx.db), 1_500_000)
        for again in (lambda: budget.reconcile(self.ctx, "acme", r, "0", "x"), lambda: budget.release(self.ctx, "acme", r, "x")):
            with self.assertRaisesRegex(MosError, "already"):
                again()

    def test_unknown_bill_stays_held_next_month(self):
        self.ready(budget=3)
        budget.reserve(self.ctx, "acme", "test", "api", 3)
        with mock.patch.object(budget, "month", lambda: "2099-01"):
            self.assertEqual(budget.committed(self.ctx.db), 3_000_000)

    def test_cannot_settle_another_business(self):
        self.ready()
        self.ready("beta", "beta-site.com", account="b-1")
        r = budget.reserve(self.ctx, "acme", "test", "api", 1)["reservation"]
        with self.assertRaisesRegex(MosError, "no reservation"):
            budget.release(self.ctx, "beta", r, "x")


class Audit(Case):
    def test_append_only_and_chain(self):
        self.ready()
        self.assertTrue(audit.verify(self.ctx.db)[0])
        for q in ("UPDATE audit_log SET actor='x'", "DELETE FROM audit_log"):
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                self.ctx.db.execute(q)

    def test_detects_edit_after_trigger_removed(self):
        self.ready()
        self.ctx.db.execute("DROP TRIGGER audit_no_update")
        self.ctx.db.execute("UPDATE audit_log SET detail='{}' WHERE seq=2")
        self.assertIn("broken at seq 2", audit.verify(self.ctx.db)[1])

    def test_detects_truncation(self):
        self.ready()
        self.post()
        self.ctx.db.execute("DROP TRIGGER audit_no_delete")
        self.ctx.db.execute("DELETE FROM audit_log WHERE seq > 2")
        self.assertFalse(audit.verify(self.ctx.db)[0])

    def test_secrets_are_redacted(self):
        audit.log(self.ctx.db, "t", "x", note="token ghp_" + "a" * 30)
        self.assertNotIn("ghp_", self.ctx.db.execute("SELECT detail FROM audit_log").fetchone()[0])


class Isolation(Case):
    def setUp(self):
        super().setUp()
        self.ready()
        self.ready("beta", "beta-site.com", account="b-1")

    def test_action_of_another_business(self):
        a = self.post()
        self.sign("acme", a)
        for f in (lambda: approvals.execute(self.ctx, "beta", a), lambda: approvals.get(self.ctx, "beta", a),
                  lambda: approvals.reject(self.ctx, "beta", a, "x")):
            with self.assertRaisesRegex(MosError, "no action"):
                f()

    def test_account_belongs_to_one_business(self):
        with self.assertRaisesRegex(MosError, "already registered to acme"):
            adapters.add_account(self.ctx, "beta", "mock", "acct-1", "write")
        self.edit("beta", '["mock:b-1"]', '["mock:b-1", "mock:acct-1"]')  # listing it is not enough
        self.approve_profile("beta")
        with self.assertRaisesRegex(MosError, "not registered to beta"):
            self.post("beta", "acct-1")

    def test_database_refuses_cross_business_links(self):
        t = workspace.new_task(self.ctx, "acme", "x")
        ev = workspace.evidence_state(self.ctx, "beta")[0]["id"]
        with self.assertRaises(sqlite3.IntegrityError):
            self.ctx.db.execute("INSERT INTO task_evidence VALUES('acme',?,?)", (t, ev))
        with self.assertRaises(sqlite3.IntegrityError):
            self.ctx.db.execute("INSERT INTO costs VALUES('r','beta',?,'p','s','api',1,NULL,'reserved','v','m','t')", (t,))

    def test_paths_cannot_leave_the_workspace(self):
        for p in ("../beta/context.md", "..\\beta\\context.md", "C:/Windows/win.ini", "/etc/passwd", "assets/../../beta/business.toml"):
            with self.assertRaisesRegex(MosError, "escapes"):
                self.ctx.ws("acme", p)
        with self.assertRaisesRegex(MosError, "escapes"):
            approvals.stage(self.ctx, "acme", "social.publish", "acct-1", {"t": 1}, ["../beta/context.md"])

    def test_junction_out_of_workspace(self):
        link = self.ctx.ws("acme", "assets") / "out"
        if sys.platform == "win32":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.ctx.ws("beta"))], check=True, capture_output=True)
        else:
            os.symlink(self.ctx.ws("beta"), link)
        with self.assertRaisesRegex(MosError, "escapes"):
            self.ctx.ws("acme", "assets/out/context.md")

    def test_bad_business_ids(self):
        for b in ("", "A", "../x", "con", "global", "a" * 50, "a b", "acme\n", "x;rm", "é-site"):
            with self.assertRaises(MosError, msg=repr(b)):
                self.ctx.ws(b)

    def test_swapped_config_is_refused(self):
        self.ctx.ws("acme", "business.toml").write_text(self.ctx.ws("beta", "business.toml").read_text())
        with self.assertRaisesRegex(MosError, "does not match workspace"):
            self.ctx.business_config("acme")

    def test_daily_run_contains_nothing_from_another_business(self):
        self.ctx.ws("beta", "context.md").write_text("## Product\nBETA-SECRET-MARKER\n")
        r = workspace.daily(self.ctx, "acme", False)
        text = self.ctx.ws("acme", r["report"]).read_text()
        self.assertNotIn("BETA", text)
        self.assertNotIn("beta", text)
