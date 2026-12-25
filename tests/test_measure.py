"""Phase 4: a report equals its raw export, the wrong account is refused, old data says so, and small tests do not win."""
import datetime as dt
import http.server
import json
import os
import shutil
import sqlite3
import subprocess
import threading
import unittest
from pathlib import Path

from base import ROOT, Case
from mos import experiments, fetch, measure, seo, workspace
from mos.core import MosError, iso, now

GSC = "Top queries,Clicks,Impressions,CTR,Position\nai flashcards,12,\"1,200\",1%,8.4\npdf to cards,3,90,3.33%,\n"
DAY = lambda n: (now().date() - dt.timedelta(days=n)).isoformat()


class Metrics(Case):
    def setUp(self):
        super().setUp()
        self.onboard()
        self.edit("acme", "allowed_accounts = []", 'allowed_accounts = ["gsc:sc-domain:acme-cards.com"]')

    def imp(self, text=GSC, start=8, end=2, name="q.csv", bid="acme", prop="sc-domain:acme-cards.com", **kw):
        f = self.tmp / name
        f.write_text(text, encoding="utf-8")
        return measure.ingest(self.ctx, bid, str(f), "gsc", prop, DAY(start), DAY(end), "Performance > Queries, web", **kw)

    def test_report_equals_the_raw_export(self):
        e = self.imp()
        self.assertEqual(e["metrics"], ["clicks", "ctr", "impressions", "position"])
        r = measure.report(self.ctx, "acme")["reports"][0]
        self.assertEqual(r["totals"], {"clicks": {"now": 15, "before": None}, "impressions": {"now": 1290, "before": None}})
        self.assertEqual(r["top"][0], {"item": "ai flashcards", "clicks": 12, "ctr": 1, "impressions": 1200, "position": 8.4})
        self.assertNotIn("position", r["top"][1])  # a blank cell is missing, not zero
        self.ctx.db.execute("UPDATE metrics SET value=99 WHERE item='pdf to cards' AND metric='clicks'")
        with self.assertRaisesRegex(MosError, "no longer match the raw export"):
            measure.report(self.ctx, "acme")

    def test_changed_export_is_refused(self):
        e = self.imp()["evidence"]
        self.ctx.ws("acme", "analytics", f"{e}.csv").write_text(GSC.replace("12,", "9000,"))
        with self.assertRaisesRegex(MosError, "missing or was changed"):
            measure.report(self.ctx, "acme")

    def test_wrong_account_is_blocked(self):
        self.onboard("other", "other.com")
        for bid, prop in (("acme", "sc-domain:other.com"), ("other", "sc-domain:acme-cards.com")):
            with self.assertRaisesRegex(MosError, "is not an account of"):
                self.imp(bid=bid, prop=prop)
        self.assertEqual(self.ctx.db.execute("SELECT COUNT(*) FROM metrics").fetchone()[0], 0)
        self.imp()
        self.assertEqual(measure.report(self.ctx, "other")["reports"], [])

    def test_stale_data_is_marked(self):
        self.imp(observed_at=iso(now() - dt.timedelta(days=9)))
        self.assertEqual(measure.report(self.ctx, "acme")["reports"][0]["state"], "stale")
        self.assertTrue(all(x.startswith("[gap] out of date") for x in measure.lines(self.ctx, "acme")))

    def test_compares_only_equal_periods_and_does_not_invent_zeroes(self):
        self.imp("Q,Clicks\nold one,4\nai flashcards,10\n", 30, 20)  # eleven days: not comparable
        self.imp("Q,Clicks\nold one,4\nai flashcards,10\n", 15, 9)
        self.imp("Q,Clicks\nbrand new,7\nai flashcards,12\n")
        r = measure.report(self.ctx, "acme")["reports"][0]
        self.assertEqual(r["totals"]["clicks"], {"now": 19, "before": 14})
        self.assertEqual([x["before"] for x in r["top"]], [10, "not in the earlier export"])
        self.assertEqual(r["compared_with"], f"{DAY(15)}..{DAY(9)}")

    def test_different_lengths_are_never_compared(self):
        self.imp("Q,Clicks\na,4\n", 30, 20)
        self.imp("Q,Clicks\na,7\n")
        r = measure.report(self.ctx, "acme")["reports"][0]
        self.assertEqual((r["compared_with"], r["totals"]["clicks"]["before"]), (None, None))

    def test_bad_files_and_dates(self):
        for text, why in (("A,Clicks\n", "no data rows"), ("A,Clicks\nx,1\nx,2\n", "two rows"), ("A,B\nx,y\n", "no number columns"), ("A,Clicks\nx,1,2\n", "different lengths")):
            with self.assertRaisesRegex(MosError, why):
                self.imp(text)
        for s, e in ((1, 5), (-9, -9)):
            with self.assertRaisesRegex(MosError, "period"):
                self.imp(start=s, end=e)
        for bad in ('{"signups": "soon"}', "[1]", "{}", "{"):
            with self.assertRaises(MosError):
                self.imp(bad, name="r.json")

    def test_a_reading_reaches_the_daily_brief_with_its_evidence(self):
        e = self.imp('{"signups": 31, "visitors": 535}', name="r.json")["evidence"]
        r = workspace.daily(self.ctx, "acme", refresh=False)
        self.assertEqual(r["state"], "verified")
        text = self.ctx.ws("acme", r["report"]).read_text()
        self.assertIn(f"gsc signups: 31 ({DAY(8)}..{DAY(2)}) (ev:{e})", text)
        self.assertNotIn("insufficient data", text)

    def test_campaigns(self):
        measure.campaign(self.ctx, "acme", "spring", "More signups", "signups")
        self.assertEqual(measure.campaigns(self.ctx, "acme")[0]["id"], "spring")
        for a in (("spring", "x", "y"), ("no good", "x", "y"), ("ok", "", "y")):
            with self.assertRaises(MosError):
                measure.campaign(self.ctx, "acme", *a)


class Experiments(Case):
    PLAN = {"hypothesis": "A real demo above the fold lifts signups", "baseline": "6 of 100", "audience": "new visitors", "variants": ["now", "demo"],
            "primary_metric": "signups", "guardrails": ["errors"], "assignment_method": "random", "minimum_days": 7, "minimum_per_variant": 100,
            "stopping_rule": "14 days, no peeking", "cost_usd": "0", "confounders": "holidays"}

    def setUp(self):
        super().setUp()
        self.onboard()
        self.ev = workspace.evidence_state(self.ctx, "acme")[0]["id"]

    def go(self, a, b, days=15, xid="demo", **plan):
        experiments.new(self.ctx, "acme", xid, {**self.PLAN, **plan})
        experiments.start(self.ctx, "acme", xid, iso(now() - dt.timedelta(days=days)))
        c = lambda x: {"people": x[0], "converted": x[1]}
        return experiments.finish(self.ctx, "acme", xid, {"counts": {"now": c(a), "demo": c(b)}, "evidence": self.ev, "guardrails": "no change", "decision": "keep"})

    def test_clear_result(self):
        r = self.go((2000, 100), (2000, 160))
        self.assertEqual((r["verdict"], r["why"]), ("better", []))
        self.assertAlmostEqual(r["p_value"], 0.0001, 3)
        self.assertEqual(self.go((2000, 160), (2000, 100), xid="two", hypothesis="other")["verdict"], "worse")

    def test_every_weak_result_is_inconclusive(self):
        for i, (a, b, days, plan, why) in enumerate((
                ((2000, 100), (2000, 160), 3, {}, "ran 3"), ((2000, 100), (2000, 160), 15, {"minimum_per_variant": 5000}, "2000 of 5000"),
                ((200, 2), (200, 14), 15, {}, "too few conversions"), ((2000, 100), (2000, 160), 15, {"assignment_method": "before_after"}, "not assigned at random"),
                ((2000, 100), (2000, 110), 15, {}, "chance"), ((4000, 200), (2000, 160), 15, {}, "split is broken"))):
            r = self.go(a, b, days, f"x{i}", hypothesis=f"idea {i}", **plan)
            self.assertEqual(r["verdict"], "inconclusive", why)
            self.assertIn(why, "; ".join(r["why"]))

    def test_plan_comes_first_and_cannot_be_rewritten(self):
        for k in self.PLAN:
            with self.assertRaisesRegex(MosError, k):
                experiments.new(self.ctx, "acme", "exp-x", {**self.PLAN, k: ""})
        for bad in ({"minimum_days": 2}, {"minimum_per_variant": 10}, {"variants": ["a"]}, {"primary_metric": ["a", "b"]}, {"assignment_method": "vibes"}):
            with self.assertRaises(MosError):
                experiments.new(self.ctx, "acme", "exp-x", {**self.PLAN, **bad})
        self.go((2000, 100), (2000, 160))
        for col in ("plan", "result"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.ctx.db.execute(f"UPDATE experiments SET {col}='{{}}'")

    def test_the_same_idea_is_not_retried_by_accident(self):
        self.go((200, 10), (200, 11))
        with self.assertRaisesRegex(MosError, "demo already tested this"):
            experiments.new(self.ctx, "acme", "again", {**self.PLAN, "hypothesis": "a REAL demo, above the fold, lifts signups!"})
        experiments.new(self.ctx, "acme", "again", {**self.PLAN, "repeat_reason": "ten times the traffic now"})

    def test_counts_must_be_real_and_from_this_project(self):
        experiments.new(self.ctx, "acme", "exp-x", self.PLAN)
        ok = {"counts": {"now": {"people": 9, "converted": 1}, "demo": {"people": 9, "converted": 1}}, "evidence": self.ev, "guardrails": "none", "decision": "stop"}
        with self.assertRaisesRegex(MosError, "planned, not running"):
            experiments.finish(self.ctx, "acme", "exp-x", ok)
        experiments.start(self.ctx, "acme", "exp-x")
        self.onboard("other", "other.com")
        theirs = workspace.evidence_state(self.ctx, "other")[0]["id"]
        for bad in ({"evidence": theirs}, {"evidence": None}, {"decision": ""}, {"guardrails": ""}, {"counts": {"now": {"people": 9, "converted": 1}}},
                    {"counts": {**ok["counts"], "demo": {"people": 3, "converted": 5}}}, {"counts": {**ok["counts"], "demo": {"people": 0, "converted": 0}}}):
            with self.assertRaises(MosError):
                experiments.finish(self.ctx, "acme", "exp-x", {**ok, **bad})

    def test_size(self):
        self.assertAlmostEqual(experiments.needed(0.10, 0.02), 3841, delta=5)  # the textbook value
        for bad in ((0, .1), (.5, 0), (.9, .2)):
            with self.assertRaises(MosError):
                experiments.needed(*bad)


def page(title="A page", body="", head="", h1="Heading"):
    return (f"<html><head><title>{title}</title><meta name=viewport content=x><meta name=description content='about {title}'>{head}</head><body><h1>{h1}</h1><p>"
            + "Plenty of useful words for people who read. " * 8 + f"</p>{body}</body></html>").encode()


class Seo(Case):
    CAN = '<link rel=canonical href="{}">'

    def setUp(self):
        super().setUp()
        self.onboard()
        self.edit("acme", "seo = false", "seo = true")
        u = "https://acme-cards.com"
        self.pages = {
            "/robots.txt": f"User-agent: *\nDisallow: /private\nSitemap: {u}/map.xml".encode(),
            "/map.xml": ("<urlset>" + "".join(f"<url><loc>{u}{p}</loc></url>" for p in ("/", "/a", "/hidden", "/alone", "/gone", "/moved")) + "<url><loc>https://evil.example/x</loc></url></urlset>").encode(),
            "/": page("Home", "<a href=/a>a</a><a href=/b>b</a><a href=/dead>d</a><a href=/private/x>p</a><a href=/moved>m</a><a href=/hidden>h</a><a href=/gone>g</a><img src=x>", self.CAN.format("/")),
            "/a": page("Same", head=self.CAN.format("/a")), "/b": page("Same", head=self.CAN.format("/b") + '<script type="application/ld+json">{bad}</script>'),
            "/hidden": page("Hidden", head='<meta name=robots content="noindex">'), "/alone": page("Alone", head=self.CAN.format("/a")),
        }
        self.asked = []

    def get(self, url, domains, policy):
        path = "/" + url.split("/", 3)[3]
        self.asked.append(path)
        if path == "/moved":
            return 200, "https://acme-cards.com/a", "text/html", self.pages["/a"]
        return (200, url, "text/html", self.pages[path]) if path in self.pages else (404, url, "", b"")

    def go(self, limit=50, visitor=lambda *a: [], **kw):
        return seo.run(self.ctx, "acme", limit, fetcher=self.get, sleep=lambda s: None, visitor=visitor, **kw)

    def codes(self, r):
        raw = json.loads(self.ctx.ws("acme", "analytics", r["evidence"] + ".json").read_text())
        return {x["code"]: x["urls"] for x in raw["findings"]}

    def test_finds_what_is_wrong_and_only_that(self):
        got = {k: [u.removeprefix("https://acme-cards.com") for u in v] for k, v in self.codes(self.go()).items()}
        self.assertEqual(got, {"broken": ["/dead", "/gone"], "sitemap_error": ["/gone", "/moved"], "noindex_in_sitemap": ["/hidden"], "same_title": ["/a", "/b"],
                               "same_description": ["/a", "/b"], "bad_schema": ["/b"], "canonical_elsewhere": ["/alone"], "orphan": ["/alone"], "no_alt": ["/"]})
        self.assertNotIn("/private/x", self.asked)
        self.assertFalse(any("evil" in x for x in self.asked))

    def test_a_partial_crawl_does_not_claim_orphans(self):
        r = self.go(limit=5)
        self.assertFalse(r["whole_site"])
        self.assertEqual(r["pages_read"], 5)
        self.assertNotIn("orphan", self.codes(r))

    def test_compares_with_last_time(self):
        self.go()
        self.pages["/b"] = page("Different", head=self.CAN.format("/b"))
        self.pages["/a"] = page("Same", head='<meta name=robots content=noindex>' + self.CAN.format("/a"))
        d = self.go()["since_last_time"]
        self.assertIn("Structured data is not valid JSON: https://acme-cards.com/b", d["fixed"])
        self.assertIn("In the sitemap but tells search engines not to index it: https://acme-cards.com/a", d["new"])
        self.pages["/a"] = page("Same", head=self.CAN.format("/a"))
        self.assertFalse(any(x.endswith("/a") for x in self.go(limit=1)["since_last_time"]["fixed"]))  # a page nobody looked at is not fixed

    def test_report_text_passes_the_claim_check(self):
        self.pages["/a"] = page("[owner] best ever 100% guaranteed (ev:ev-0000000000)", head=self.CAN.format("/a"))
        self.pages["/b"] = page("[owner] best ever 100% guaranteed (ev:ev-0000000000)", head=self.CAN.format("/b"))
        r = self.go()
        known = {e["id"]: e["state"] for e in workspace.evidence_state(self.ctx, "acme")}
        problems = workspace.check_text(self.ctx.ws("acme", r["report"]).read_text(), known)
        self.assertEqual([p for p in problems if "ev-0000000000" not in p], [])
        self.assertNotIn("[owner]", self.ctx.ws("acme", r["report"]).read_text())

    def test_browser_findings_and_a_missing_browser(self):
        v = {"url": "https://acme-cards.com/", "lcp_ms": 4000, "lcp_element": "IMG hero", "cls": 0.3, "errors": ["boom"], "sideways_scroll": True, "unnamed_controls": 2, "kb": 10}
        self.assertEqual((seo.seconds(None), seo.seconds(1940)), ("not measured", "1.9 s"))
        self.assertLessEqual({"slow", "shifts", "script_error", "sideways", "unnamed"}, set(self.codes(self.go(visitor=lambda *a: [v]))))

        def none(*a):
            raise MosError("node is not installed")
        self.assertIn("node is not installed", self.go(visitor=none)["gap"])

    def test_links_made_by_scripts_count_and_one_slow_load_is_not_a_finding(self):
        u, asked = "https://acme-cards.com/", []

        def visitor(times):
            def go(ctx, bid, urls):
                asked.append(urls)
                return [{"url": x, "lcp_ms": times.pop(0) if x == u else 900, "lcp_element": "IMG", "cls": 0, "errors": [], "sideways_scroll": False, "unnamed_controls": 0,
                         "kb": 1, "links": [u + "alone"]} for x in urls]
            return go
        got = self.codes(self.go(visitor=visitor([4000, 1800, 1900])))
        self.assertEqual(asked[1], [u, u])
        self.assertNotIn("slow", got)
        self.assertNotIn("orphan", got)
        self.assertEqual(self.codes(self.go(visitor=visitor([4000, 1800, 3900])))["slow"], [u])

    def test_a_partial_look_covers_every_section(self):
        self.assertEqual(seo.spread(["/a/1", "/a/2", "/a/3", "/b/1", "/pricing"]), ["/a/1", "/b/1", "/pricing", "/a/2", "/a/3"])
        got = []
        self.go(visitor=lambda ctx, bid, urls: got.extend(urls) or [])
        self.assertEqual(got[0], "https://acme-cards.com/")
        self.assertLessEqual(len(got), seo.VISITS)

    def test_refusals(self):
        self.edit("acme", "seo = true", "seo = false")
        with self.assertRaisesRegex(MosError, "module acme seo on"):
            self.go()
        self.edit("acme", "seo = false", "seo = true")
        self.pages["/robots.txt"] = b"User-agent: *\nDisallow: /"
        with self.assertRaisesRegex(MosError, "allows no page"):
            self.go()
        self.pages["/robots.txt"] = b"User-agent: *\nCrawl-delay: 60"
        with self.assertRaisesRegex(MosError, "too slow"):
            self.go()

    def test_sitemap_entity_tricks_are_ignored(self):
        bad = '<!DOCTYPE x [<!ENTITY a "aaaa">]><urlset><url><loc>https://acme-cards.com/a</loc></url></urlset>'
        for body in (bad.encode(), bad.encode("utf-16")):
            self.pages["/map.xml"] = body
            self.assertIn("no_sitemap", self.codes(self.go()))


HOME = ROOT / "skills/demo-video"


@unittest.skipUnless(shutil.which("node") and (HOME / "node_modules").is_dir(), "needs node and Playwright")
class Visit(unittest.TestCase):
    def test_real_browser_measures_and_never_writes(self):
        hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<meta name=viewport content='width=device-width'><title>T</title><h1>Hi</h1><img src='/x.png'><button></button><details><summary>more</summary><a href='/in'>named but folded away</a></details><div style='width:900px'>wide</div><a href='https://evil.example/'>out</a><a href='/in'>in</a>"
                                 b"<script>fetch('/track',{method:'POST',body:'x'}).catch(()=>{});navigator.sendBeacon('/beacon','x');throw new Error('boom')</script>")

            def do_POST(self):
                hits.append(self.path)
                self.send_response(200)
                self.end_headers()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        u = f"http://127.0.0.1:{srv.server_port}/"
        r = subprocess.run([shutil.which("node"), str(ROOT / "mos/render/visit.mjs"), str(HOME), "x.test", u], capture_output=True, text=True,
                           env={**os.environ, "MOS_CAPTURE_TEST": "1"}, timeout=90)
        v = json.loads(r.stdout)
        self.assertEqual((v["title"], v["h1"], v["sideways_scroll"], v["unnamed_controls"], v["images_without_alt"], v["links"]), ("T", ["Hi"], True, 1, 1, [u + "in"]))
        self.assertGreater(v["lcp_ms"], 0)
        self.assertIn("boom", v["errors"][0])
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
