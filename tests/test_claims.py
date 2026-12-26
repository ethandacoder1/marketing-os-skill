"""What copy may say, and what counts as proof."""
import json
import os
import unittest
from unittest import mock

from base import ROOT, Case, site, HTML
from mos import adapters, claims, registry, voice, workspace
from mos.core import Ctx, MosError, find_data

LIES = ["Trusted by 10,000 students", "Join 10,000+ bakers", "Join thousands of happy customers", "Loved by teachers everywhere", "Over a million downloads", "Rated 4.9 out of 5", "A five-star bakery",
        "Study 3 times faster", "Twice as fast as paper", "Save 10 hours a week", "Save up to 5 hours", "The world's best coffee", "Award-winning service", "The leading app for runners", "Our unbeatable bread",
        "The best coffee in town", "Best pizza in Chicago", "#1 app", "Double your sales", "Never fail an exam again", "You'll rank on page one", "You will make $500", "Risk-free", "Clinically proven",
        "Dermatologists recommend it", "It cures acne", "Reduces anxiety, FDA approved", "Only 3 spots left", "Offer ends tonight", "Last chance", "As seen on TV", "Featured in Forbes", "Recommended by nurses",
        '"This changed my life" - Sarah', "Up 40% this year", "Now $5", "50,000 orders shipped", "Hundreds of teams use it"]
FINE = ["Our 100% rye loaf is back", "Try the best parts first", "Fresh sourdough, baked every morning at six", "Open 7 to 3, Tuesday to Sunday", "Two flavours: plain and seeded", "Pick 5 cards and start",
        "Best served warm in a bowl", "We bake 40 loaves a day and stop when they are gone", "Bring a friend on 12 January", "It takes 2 minutes", "Our customers ask for this one", "Paste your notes and get cards",
        'We call it "the brick" because it is heavy', "Made by three people in Leeds", "You will need a bowl and a spoon", "A guide for people who hate running"]


class Rules(unittest.TestCase):
    def test_every_common_false_claim_is_caught(self):
        self.assertEqual([x for x in LIES if not claims.check_text(x, {}, public=True)], [])

    def test_honest_lines_pass(self):
        self.assertEqual([(x, claims.check_text(x, {}, public=True)) for x in FINE if claims.check_text(x, {}, public=True)], [])

    def test_the_blind_sets(self):
        """Lines written by someone who had not seen the rules. The floor is what was measured; it may rise, never fall."""
        read = lambda f: [x for x in (ROOT / "evals" / f).read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("# ")]
        share = lambda f: sum(bool(claims.check_text(x, {}, public=True)) for x in read(f)) / len(read(f))
        self.assertGreaterEqual(share("false-claims-seen.txt"), .95)
        self.assertGreaterEqual(share("false-claims-unseen.txt"), .60)
        self.assertLessEqual(share("honest-lines.txt"), .01)

    def test_a_label_excuses_a_note_but_never_a_promise_or_public_words(self):
        self.assertEqual(claims.check_text("[hypothesis] signups could rise 10%", {}), [])
        self.assertTrue(claims.check_text("[hypothesis] guaranteed to work", {}))
        self.assertIn("draft label", " ".join(claims.check_text("[proposal] come and see us", {}, public=True)))
        self.assertEqual(len(claims.check_text("[estimated] save 10 hours a week", {}, public=True)), 2)  # the label and the number, not just the label

    def test_an_evidence_tag_alone_proves_nothing(self):
        k = {"ev-0123456789": "fresh"}
        self.assertTrue(claims.check_text("Trusted by 10,000 students (ev:ev-0123456789)", k))
        self.assertEqual(claims.check_text("- [observed] the page says trusted by 10,000 students (ev:ev-0123456789)", k), [])
        self.assertIn("draft label or evidence tag", " ".join(claims.check_text("Hello (ev:ev-0123456789)", k, public=True)))


class Ledger(Case):
    def setUp(self):
        super().setUp()
        page = HTML.replace(b"</body>", b"<script>var x='secret sauce 77%'</script><p>Trusted by 5,000 students.</p><p>Ships in <b>2</b> days, 98% on time.</p></body>")
        self.onboard(pages={"/": page})
        self.own = self.ctx.db.execute("SELECT id FROM evidence WHERE kind='page'").fetchone()[0]

    def ev(self, text, source="https://news.example.com/a", kind="page", quality="observed", ext="txt", **kw):
        return workspace.add_evidence(self.ctx, "acme", kind, source, text.encode(), ext, quality=quality, **kw)

    def public(self, text):
        return claims.check(self.ctx, "acme", text)

    def test_a_claim_needs_the_exact_words_of_its_source(self):
        e = self.ev("In our test the Acme app was rated 4.8 out of 5 by 212 readers.")
        for quote, why in (("rated 4.9 out of 5", "not in the source"), ("rated", "at least two words"), ("the Acme app was", "does not contain")):
            with self.assertRaisesRegex(MosError, why):
                claims.add(self.ctx, "acme", "Rated 4.8 out of 5 by 212 readers", e, quote)
        self.assertTrue(self.public("Rated 4.8 out of 5 by 212 readers"))
        claims.add(self.ctx, "acme", "Rated 4.8 out of 5 by 212 readers", e, "rated 4.8 out of 5 by 212 readers")
        self.assertEqual(self.public("Rated 4.8 out of 5 by 212 readers. Come and try it."), [])
        self.assertTrue(self.public("Rated 4.9 out of 5 by 212 readers"))
        self.assertTrue(self.public("Rated 4.8 out of 5 by 212 readers, and trusted by 9,000 schools"))

    def test_the_projects_own_page_cannot_vouch_for_it(self):
        with self.assertRaisesRegex(MosError, "own website"):
            claims.add(self.ctx, "acme", "Trusted by 5,000 students", self.own, "Trusted by 5,000 students")
        claims.add(self.ctx, "acme", "98% on time", self.own, "2 days, 98% on time")  # a plain fact about the service may
        self.assertEqual(self.public("98% on time"), [])

    def test_code_on_a_page_is_not_something_it_says(self):
        with self.assertRaisesRegex(MosError, "not in the source"):
            claims.add(self.ctx, "acme", "77% off", self.own, "secret sauce 77%")

    def test_the_owners_word_covers_counts_but_not_health_or_praise(self):
        e = self.ev("We have 1,200 customers. Dentists recommend it.", source="owner statement in chat", kind="note", quality="owner_stated")
        self.assertEqual(claims.add(self.ctx, "acme", "1,200 customers", e, "We have 1,200 customers")["rests_on"], "the owner's word")
        with self.assertRaisesRegex(MosError, "outside source"):
            claims.add(self.ctx, "acme", "Dentists recommend it", e, "Dentists recommend it")

    def test_an_estimate_and_a_foreign_source_are_refused(self):
        e = self.ev("about 900 customers", kind="note", quality="estimated")
        with self.assertRaisesRegex(MosError, "estimate"):
            claims.add(self.ctx, "acme", "900 customers", e, "about 900 customers")
        self.onboard("beta", "beta.example")
        with self.assertRaisesRegex(MosError, "not in this business"):
            claims.add(self.ctx, "beta", "900 customers", e, "about 900 customers")

    def test_a_claim_dies_with_its_source(self):
        e = self.ev("Rated 4.8 out of 5 by 212 readers")
        claims.add(self.ctx, "acme", "Rated 4.8 out of 5", e, "Rated 4.8 out of 5 by 212")
        f = self.ctx.ws("acme", self.ctx.db.execute("SELECT path FROM evidence WHERE id=?", (e,)).fetchone()[0])
        f.write_text("Rated 4.8 out of 5 by 212 readers, honest")
        self.assertTrue(self.public("Rated 4.8 out of 5"))
        self.assertFalse(claims.listing(self.ctx, "acme")[0]["usable"])

    def test_a_changed_source_cannot_start_a_claim(self):
        e = self.ev("Rated 4.1 out of 5 by 212 readers")
        self.ctx.ws("acme", self.ctx.db.execute("SELECT path FROM evidence WHERE id=?", (e,)).fetchone()[0]).write_text("Rated 4.9 out of 5 by 212 readers")
        with self.assertRaisesRegex(MosError, "capture the source again"):
            claims.add(self.ctx, "acme", "Rated 4.9 out of 5", e, "Rated 4.9 out of 5")

    def test_a_row_slipped_into_the_ledger_still_needs_its_proof(self):
        e = self.ev("Rated 4.1 out of 5 by 212 readers")
        self.ctx.db.execute("INSERT INTO claims VALUES('acme','c-00000000','Rated 4.9 out of 5',?,'rated 4.9 out of 5','2026-01-01T00:00:00Z',NULL)", (e,))
        self.assertTrue(self.public("Rated 4.9 out of 5"))

    def test_scarcity_runs_out(self):
        e = self.ev("Only 3 seats left")
        claims.add(self.ctx, "acme", "Only 3 seats left", e, "Only 3 seats left")
        self.assertEqual(self.public("Only 3 seats left"), [])
        with mock.patch.dict(claims.SHORT_LIVED, {"scarcity": 0}):
            self.assertTrue(self.public("Only 3 seats left"))

    def test_a_claim_cannot_be_rewritten_and_can_be_dropped(self):
        e = self.ev("Rated 4.8 out of 5 by 212 readers")
        c = claims.add(self.ctx, "acme", "Rated 4.8 out of 5", e, "Rated 4.8 out of 5")["claim"]
        with self.assertRaisesRegex(Exception, "cannot be rewritten"):
            self.ctx.db.execute("UPDATE claims SET text='Rated 5.0 out of 5'")
        claims.drop(self.ctx, "acme", c)
        self.assertTrue(self.public("Rated 4.8 out of 5"))

    def test_a_listed_price_is_a_fact(self):
        self.assertTrue(self.public("Yours for $9.99"))
        self.ctx.ws("acme", "product.toml").write_text("prices = [9.99]\n")
        self.assertEqual(self.public("Yours for $9.99"), [])
        self.assertTrue(self.public("Yours for $8.99"))

    def test_nothing_is_queued_with_an_unproven_claim_in_it(self):
        self.owner()
        self.edit("acme", "allowed_accounts = []", 'allowed_accounts = ["mock:acct-1"]')
        adapters.add_account(self.ctx, "acme", "mock", "acct-1", "write")
        self.approve_profile()
        with self.assertRaisesRegex(MosError, "claims: "):
            self.post(text="Join 10,000 happy students")
        with self.assertRaisesRegex(MosError, "claims: "):
            self.post(extra={"alt": ["fine", "Clinically proven"]})

    def test_qa_reads_the_words_of_a_page_not_its_code(self):
        t = workspace.new_task(self.ctx, "acme", "page")
        self.ctx.ws("acme", "campaigns").joinpath("p.html").write_text("<style>a{width:100%}</style><h1>Hello</h1><p>Delve into notes</p>")
        h = {k: "" for k in workspace.HANDOFF} | {"business_id": "acme", "task_id": t, "evidence_refs": [self.own], "artifact_paths": ["campaigns/p.html"], "approval_required": False}
        workspace.handoff(self.ctx, "acme", t, h)
        workspace.advance(self.ctx, "acme", t, "drafting")
        workspace.advance(self.ctx, "acme", t, "QA")
        r = workspace.qa(self.ctx, "acme", t)
        self.assertEqual(len(r), 1, r)
        self.assertIn("machine-made", r[0])


class Voice(Case):
    def setUp(self):
        super().setUp()
        self.onboard()

    def test_cliches_are_flagged_unless_the_owner_writes_that_way(self):
        bad = "In today's fast-paced world, unlock your potential. It's not just a card, it's a journey."
        self.assertGreaterEqual(len(voice.problems(self.ctx, "acme", bad)), 3)
        self.assertEqual(voice.problems(self.ctx, "acme", "Paste your notes. Get cards. Go outside."), [])
        voice.learn(self.ctx, "acme", "we delve every single day here", "instagram")
        self.assertEqual(voice.problems(self.ctx, "acme", "Delve in with us"), [])

    def test_what_the_owner_keeps_cutting_is_remembered(self):
        for i in range(2):
            voice.edit(self.ctx, "acme", f"Discover fantastic bread number {i}", f"Bread number {i}, still warm")
        self.assertIn("fantastic", voice.brief(self.ctx, "acme")["you_keep_cutting"])
        self.assertIn("keeps cutting", " ".join(voice.problems(self.ctx, "acme", "A fantastic loaf")))
        voice.learn(self.ctx, "acme", "honestly fantastic loaf today folks", "instagram")
        self.assertEqual(voice.problems(self.ctx, "acme", "A fantastic loaf"), [])

    def test_habits_wait_for_enough_samples(self):
        self.assertIn("insufficient", voice.learn(self.ctx, "acme", "warm bread at six today", "x")["habits"])
        b = voice.learn(self.ctx, "acme", "we're out of rye again\n---\nback at six! bring a bag", "x")
        self.assertEqual(b["samples"], 3)
        self.assertEqual(b["habits"]["texts_starting_in_lower_case"], "3 of 3")
        with self.assertRaisesRegex(MosError, "no new samples"):
            voice.learn(self.ctx, "acme", "warm bread at six today", "x")

    def test_a_secret_is_not_kept_as_a_sample(self):
        with self.assertRaisesRegex(MosError, "credential"):
            voice.learn(self.ctx, "acme", "my password: hunter2hunter2 is here", "notes")


class Experts(Case):
    def go(self, text, **kw):
        with mock.patch.object(registry, "location", lambda c, e: ROOT / e["path"]):
            return registry.route(self.ctx, "acme", text, **kw)

    def test_every_expert_can_be_chosen(self):
        routes = json.loads((ROOT / "config/routing.json").read_text(encoding="utf-8"))["routes"]
        menu = registry.menu(self.ctx)
        self.assertGreaterEqual(len(menu), 56)
        self.assertEqual(set(menu) - {r["primary"] for r in routes}, set())
        self.assertEqual([n for n, w in menu.items() if len(w) < 20], [])
        self.assertEqual({s for r in routes for s in r["supporting"]} - set(menu), set())
        for r in routes:
            self.assertTrue((ROOT / r["workflow"]).is_file(), r["workflow"])

    def test_the_menu_comes_with_a_guess_and_a_choice_ends_it(self):
        self.onboard()
        r = self.go("sort out why folks vanish after a day")
        self.assertIn("churn-prevention", r["menu"])
        r = self.go("sort out why folks vanish after a day", expert="onboarding")
        self.assertEqual((r["primary"]["name"], "menu" in r), ("onboarding", False))
        for name, why in (("ads", "not on the menu"), ("nope", "not on the menu"), ("seo-audit", "module 'seo' is off")):
            with self.assertRaisesRegex(MosError, why):
                self.go("x", expert=name)

    def test_the_readmes_own_examples_arrive(self):
        self.onboard()
        self.edit("acme", "seo = false", "seo = true")
        for text, want in {"write a week of posts for my app": "social", "audit my website": "seo-audit", "what should I fix first?": "om:startup-diagnosis", "weekly report": "om:marketing-reporting",
                           "plan a fair test for my pricing page": "ab-testing", "find podcasts for my app": "public-relations"}.items():
            self.assertEqual(self.go(text)["primary"]["name"], want, text)


class Folders(Case):
    def test_projects_can_live_apart_from_the_code(self):
        data = self.tmp / "mine"
        data.mkdir()
        (self.tmp / ".data-folder").write_text(str(data))
        with mock.patch.dict(os.environ, {"MOS_ROOT": str(self.tmp)}):
            c = Ctx()
        self.addCleanup(c.close)
        self.assertEqual((c.root, c.data), (self.tmp.resolve(), data.resolve()))
        workspace.onboard(c, "acme", "https://acme-cards.com/", site(), lambda s: None)
        self.assertTrue((data / "workspaces/acme/context.md").is_file() and (data / "runtime/marketing_os.db").is_file())
        self.assertFalse((self.tmp / "workspaces").exists())
        self.assertTrue(registry.route(c, "acme", "zzz")["context_first"][0].startswith(data.resolve().as_posix()))

    def test_a_missing_data_folder_is_an_error_not_a_fresh_start(self):
        (self.tmp / ".data-folder").write_text(str(self.tmp / "gone"))
        with self.assertRaisesRegex(MosError, "missing"):
            find_data(self.tmp)

    def test_a_plugins_own_folder_never_holds_projects(self):
        for kept in ("cache", "marketplaces"):
            self.assertEqual(find_data(self.tmp / "plugins" / kept / "x" / "1.0").name, ".marketing-os")
        self.assertEqual(find_data(self.tmp / "plugins"), self.tmp / "plugins")


if __name__ == "__main__":
    unittest.main()
