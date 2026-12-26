"""Text posts, the calendar, drafts in Buffer, and learning from results."""
import datetime as dt
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

from base import Case
from mos import adapters, approvals, claims, cli, guard, kill, measure, posting, posts, schedule
from mos.core import MosError, iso, now

CH = "65a1b2c3d4e5f60718293a4b"
DAY = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
LINK = "https://acme-cards.com/?utm_source={0}&utm_medium=social&utm_campaign=week-1"


def P(i, platform="linkedin", text=None, **kw):
    return {"id": f"p{i}", "platform": platform, "date": DAY(i), "time": "09:00", "goal": "reach", "why": "Students plan their week on Mondays.",
            "text": text or f"Lecture number {i} is still on your desk. Paste it in and quiz yourself on the bus.", **kw}


class Posts(Case):
    def setUp(self):
        super().setUp()
        self.onboard()

    def write(self, *p):
        d = self.ctx.ws("acme", "campaigns", "week-1")
        d.mkdir(exist_ok=True)
        (d / "posts.json").write_text(json.dumps({"posts": list(p)}), encoding="utf-8")

    def bad(self, *p):
        self.write(*p)
        return " | ".join(posts.problems(self.ctx, "acme", "week-1"))

    def test_a_good_week_becomes_a_kit_and_a_calendar(self):
        self.write(P(2, "x", "Quiz yourself on the bus: " + LINK.format("x"), goal="sale"), P(1), P(3, "bluesky", "Notes in, cards out, bus home."), P(4, "threads", "What do you still write by hand? 🖊️"))
        r = posts.build(self.ctx, "acme", "week-1")
        d = self.ctx.ws("acme", r["folder"])
        t, c = (d / "posts.txt").read_text(encoding="utf-8"), (d / "calendar.ics").read_bytes()
        self.assertLess(t.index("Lecture number 1"), t.index("Quiz yourself on the bus:"))
        self.assertEqual((c.count(b"BEGIN:VEVENT"), c.count(b"END:VEVENT"), c.count(b"\r\n") == c.count(b"\n")), (4, 4, True))
        self.assertLessEqual(max(map(len, c.split(b"\r\n"))), 75)

    def test_each_rule_catches_its_mistake(self):
        for p, why in ((P(1, "x", "a " * 200), "allows 280"), (P(1, "bluesky", "word " * 70), "allows 300"), (P(1, "threads", "🖊️" * 200), "allows 500"), (P(1, "tiktok"), "does not take"),
                       (P(-1), "has passed"), (P(1, time="9am"), "time looks like"), (P(1, text="one two #a #b #c #d #e #f"), "6 hashtags"), (P(1, "instagram"), "needs an image"),
                       (P(1, text="Hello [name], come in"), "placeholder"), (P(1, text="See https://evil.example/x now"), "leaves the business"), (P(1, text="See https://acme-cards.com/ now"), "utm_source=linkedin"),
                       (P(1, text="Join 10,000 students"), "numeric claim"), (P(1, text="Delve into your notes"), "machine-made"), (P(1, goal="viral"), "goal is one of"), (P(1, colour="red"), "unknown field"),
                       (P(1, "google-business", "Call us on 0113 496 0000 today"), "phone number"), (P(1, first_comment="Guaranteed"), "guarantee")):
            self.assertIn(why, self.bad(p))

    def test_posts_must_differ_from_each_other(self):
        self.assertIn("opens like", self.bad(P(1, text="Lecture notes piling up again? Try this."), P(2, text="Lecture notes piling up again? Try that.")))
        self.assertIn("same words", self.bad(P(1, text="Same old words here"), P(2, "facebook", "Same old words here")))
        self.assertIn("ask for a sale", self.bad(*(P(i, goal="sale") for i in range(1, 5))))

    def test_a_kill_switch_stops_the_kit(self):
        self.write(P(1))
        kill.engage(self.ctx, "acme", "stop")
        with self.assertRaisesRegex(MosError, "kill"):
            posts.build(self.ctx, "acme", "week-1")

    def test_a_text_campaign_can_be_logged_and_learned_from(self):
        self.write(P(1))
        rate = {"a": 40, "b": 8, "c": 9}
        for h, n in rate.items():
            u = f"https://www.linkedin.com/posts/{h}"
            posting.posted(self.ctx, "acme", "week-1", "linkedin", u, f"Hook {h}", iso(now() - dt.timedelta(days=2)))
            posting.result(self.ctx, "acme", u, {"views": 1000, "link_clicks": n})
        r = posting.learn(self.ctx, "acme")["linkedin"]
        self.assertEqual(r["keep"], "Hook a")
        self.assertIn("40 link clicks", r["because"])
        w = self.ctx.ws("acme", schedule.weekly(self.ctx, "acme")["report"]).read_text(encoding="utf-8")
        self.assertIn("keep openings like: Hook a", w)
        self.assertIn("next, test the same kind of opening", w)

    def test_a_small_lead_is_not_called_a_winner(self):
        rows = [{"hook": h, "views": 1000, "counts": {"shares": n}} for h, n in (("a", 12), ("b", 9), ("c", 8))]
        self.assertIsNone(posting.winner(rows)["keep"])
        rows[0]["counts"]["shares"] = 9
        self.assertIsNone(posting.winner([{**rows[0], "views": 500}, {**rows[1], "counts": {"shares": 0}}, {**rows[2], "counts": {"shares": 0}}])["keep"])  # too few to mean anything


class Buffer(Case):
    def setUp(self):
        super().setUp()
        self.ready()
        self.edit("acme", 'allowed_accounts = ["mock:acct-1"]', f'allowed_accounts = ["mock:acct-1", "buffer:{CH}"]')
        self.approve_profile()
        adapters.add_account(self.ctx, "acme", "buffer", CH, "write")
        d = self.ctx.ws("acme", "campaigns", "week-1")
        d.mkdir()
        (d / "posts.json").write_text(json.dumps({"posts": [P(1), P(2, "facebook", "Bus stop revision club, anyone?")]}))

    def call(self, tool="create_post", server="buffer", **kw):
        return guard.reason(self.ctx, f"mcp__{server}__{tool}", kw)

    def out(self, sign=True):
        a = posts.stage_drafts(self.ctx, "acme", "week-1", {"linkedin": CH})[0]["action"]
        if sign:
            self.sign("acme", a)
        return a

    def go(self):
        a = self.out()
        self.assertIsNone(self.call("list_channels"))
        return a, approvals.execute(self.ctx, "acme", a)["call"]["arguments"]

    def test_a_signed_post_goes_over_once_as_a_draft(self):
        a, args = self.go()
        self.assertIs(args["saveToDraft"], True)
        self.assertIsNone(self.call(**args))
        self.assertIn("never sent twice", self.call(**args))
        r = approvals.handed_over(self.ctx, "acme", a, "a" * 24)
        self.assertEqual(r["status"], "verified")
        with self.assertRaisesRegex(MosError, "only a post that was just handed over"):
            approvals.handed_over(self.ctx, "acme", a, "a" * 24)

    def test_every_other_write_is_refused(self):
        _, args = self.go()
        for tool in ("edit_post", "delete_post", "create_idea", "upload_asset", "something_new"):
            self.assertIn("never uses", self.call(tool, postId="1"))
        for change, why in (({"saveToDraft": False}, "Only drafts"), ({"text": args["text"] + "!"}, "not signed"), ({"channelId": "x"}, "not signed"), ({"mode": "shareNow"}, "did not sign mode"),
                            ({"metadata": {"linkedin": {}}}, "not signed"), ({"schedulingType": "notification"}, "not signed")):
            self.assertIn(why, self.call(**{**args, **change}), change)
        self.assertIn("Only drafts", self.call(**{k: v for k, v in args.items() if k != "saveToDraft"}))

    def test_a_connector_with_a_random_name_is_still_recognised(self):
        _, args = self.go()
        self.assertIn("Only drafts", self.call(server="0fd5eb7c", **{**args, "saveToDraft": False}))
        self.assertIn("never uses", self.call("delete_post", server="0fd5eb7c", postId="1"))
        self.assertIn("never uses", self.call("Delete-Post", server="0fd5eb7c", postId="1"))
        self.assertIn("never uses", self.call("edit-post", postId="1"))
        self.assertIsNone(self.call("create_post", server="some_blog", title="x"))
        self.assertIsNone(guard.reason(self.ctx, "Bash", {}))

    def test_unsigned_means_no(self):
        a = self.out(sign=False)
        self.call("list_channels")
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)
        r = approvals.get(self.ctx, "acme", a)
        self.assertIn("not signed", self.call(**approvals.handoff_call(CH, json.loads(r["payload"]))))

    def test_marking_it_executing_in_the_database_is_not_a_signature(self):
        a = self.out(sign=False)
        self.ctx.db.execute("UPDATE actions SET status='executing', signature='x' WHERE id=?", (a,))
        args = approvals.handoff_call(CH, json.loads(approvals.get(self.ctx, "acme", a)["payload"]))
        self.assertIn("signature", self.call(**args))

    def test_the_kill_switch_and_the_clock_stop_a_handover(self):
        a, args = self.go()
        self.ctx.db.execute("UPDATE actions SET updated_at=? WHERE id=?", (iso(now() - dt.timedelta(hours=1)), a))
        self.assertIn("too old", self.call(**args))
        self.ctx.db.execute("UPDATE actions SET updated_at=? WHERE id=?", (iso(), a))
        kill.engage(self.ctx, "acme", "stop")
        with self.assertRaisesRegex(MosError, "kill"):
            self.call(**args)

    def test_no_handover_until_the_guard_is_seen_working(self):
        a = self.out()
        with self.assertRaisesRegex(MosError, "guard is not running"):
            approvals.execute(self.ctx, "acme", a)
        self.assertEqual(approvals.get(self.ctx, "acme", a)["status"], "approved")

    def test_no_clear_answer_is_unknown_and_final(self):
        a, _ = self.go()
        self.assertEqual(approvals.handed_over(self.ctx, "acme", a)["status"], "unknown_outcome")
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)

    def test_the_hook_refuses_what_it_cannot_read(self):
        for raw in (b"not json", b"{}", json.dumps({"tool_name": "mcp__buffer__delete_post", "tool_input": {}}).encode()):
            out = io.StringIO()
            with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(raw))), mock.patch.object(guard, "Ctx", lambda: mock.Mock(wraps=self.ctx, close=lambda: None)), mock.patch.object(sys, "stdout", out):
                self.assertEqual(guard.main(), 0)
            self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")


class GoogleReports(unittest.TestCase):
    GA = {"dimension_headers": [{"name": "sessionSource"}], "metric_headers": [{"name": "sessions"}, {"name": "keyEvents"}],
          "rows": [{"dimension_values": [{"value": "tiktok"}], "metric_values": [{"value": "120"}, {"value": "4"}]}, {"dimension_values": [{"value": "google"}], "metric_values": [{"value": "80"}, {"value": "9"}]}]}

    def read(self, d):
        return measure.parse(json.dumps(d).encode(), ".json")

    def test_an_analytics_report(self):
        want = [("sessionsource", "tiktok", "sessions", 120.0), ("sessionsource", "tiktok", "key_events", 4.0), ("sessionsource", "google", "sessions", 80.0), ("sessionsource", "google", "key_events", 9.0)]
        self.assertEqual(self.read(self.GA), want)
        camel = json.loads(json.dumps(self.GA).replace("dimension_headers", "dimensionHeaders").replace("metric_headers", "metricHeaders").replace("dimension_values", "dimensionValues").replace("metric_values", "metricValues"))
        self.assertEqual(self.read(camel), want)

    def test_a_search_console_answer(self):
        r = self.read({"rows": [{"keys": ["rye bread"], "clicks": 3, "impressions": 90, "ctr": 0.03, "position": 8.1}], "responseAggregationType": "byProperty"})
        self.assertIn(("query", "rye bread", "clicks", 3.0), r)
        self.assertEqual(self.read({"rows": [{"clicks": 3, "impressions": 90}]})[0], ("total", "total", "clicks", 3.0))

    def test_an_empty_or_doubled_report_is_refused(self):
        for d in ({**self.GA, "rows": []}, {**self.GA, "rows": self.GA["rows"] * 2}, {"rows": [{"keys": ["a"], "note": "x"}]}):
            with self.assertRaises(MosError):
                self.read(d)


if __name__ == "__main__":
    unittest.main()
