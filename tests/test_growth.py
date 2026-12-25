"""Phase 3: leads, opt-outs, outreach, the Buffer request builder, posting kits, results and product drift."""
import datetime as dt
import json
import shutil
import subprocess
import threading
import unittest
from unittest import mock

from base import Case
from mos import adapters, approvals, audit, creative, outreach, posting, workspace
from mos.core import Ctx, MosError, iso, now

PAGE = b"<html><body><h1>Riverside Tutoring</h1><p>Partnerships: partners@riverside-tutoring.com</p></body></html>"
ADDRESS = "Acme Cards, 1 Example Street, Springfield, IL 62701"


class Growth(Case):
    APPROVED = True  # signing is slow, so classes that never stage an action skip it

    def setUp(self):
        super().setUp()
        self.onboard()
        self.edit("acme", "allowed_accounts = []", 'allowed_accounts = ["mock:acct-1"]')
        adapters.add_account(self.ctx, "acme", "mock", "acct-1", "write")
        self.on()
        if self.APPROVED:
            self.owner()
            self.approve_profile()

    def on(self, bid="acme"):
        self.edit(bid, "outreach = false", "outreach = true")
        p = self.ctx.ws(bid, "business.toml")
        p.write_text(p.read_text(encoding="utf-8") + f'\n[outreach]\nsender = "Sam at Acme"\npostal_address = "{ADDRESS}"\n', encoding="utf-8")

    def lead(self, bid="acme", domain="riverside-tutoring.com", contact="partners@riverside-tutoring.com", page=PAGE, **kw):
        e = workspace.add_evidence(self.ctx, bid, "lead", f"https://{domain}/contact", page, "html", quality="observed")
        return outreach.add_lead(self.ctx, bid, {"domain": domain, "company": "Riverside", "contact": contact, "role": "partnerships inbox",
                                                 "evidence_id": e, "fit": "tutors make cards for students", "confidence": "medium", **kw})

    def mail(self, step=1, **kw):
        return {"domain": "riverside-tutoring.com", "to": "partners@riverside-tutoring.com", "subject": "Cards for your students", "step": step,
                "body": f"Hello, this is Sam at Acme. We make flash cards. Tell me not to email again and I will stop. You can unsubscribe by replying.\n{ADDRESS}", **kw}

    def stage(self, step=1, **kw):
        return approvals.stage(self.ctx, "acme", "outreach.email", "acct-1", self.mail(step, **kw))

    def age(self, days=5):
        self.ctx.db.execute("UPDATE outreach_log SET at=?", (iso(now() - dt.timedelta(days=days)),))


class Leads(Growth):
    APPROVED = False

    def test_module_must_be_on(self):
        self.edit("acme", "outreach = true", "outreach = false")
        with self.assertRaisesRegex(MosError, "is off"):
            self.lead()

    def test_address_must_be_published_in_the_evidence(self):
        with self.assertRaisesRegex(MosError, "never guess"):
            self.lead(contact="sam@riverside-tutoring.com")
        with self.assertRaisesRegex(MosError, "never guess"):  # part of a longer published address is still a guess
            self.lead(contact="ners@riverside-tutoring.com")

    def test_evidence_must_be_a_fresh_lead_page(self):
        self.lead()
        e = workspace.add_evidence(self.ctx, "acme", "page", "https://acme-cards.com/x", PAGE, "html", quality="observed")
        with self.assertRaisesRegex(MosError, "kind 'lead'"):
            self.lead(domain="other-tutors.com", evidence_id=e)
        self.ctx.db.execute("UPDATE evidence SET observed_at=? WHERE id<>?", (iso(now() - dt.timedelta(days=100)), e))
        old = self.ctx.db.execute("SELECT id FROM evidence WHERE kind='lead'").fetchone()["id"]
        with self.assertRaisesRegex(MosError, "fresh"):
            self.lead(domain="other-tutors.com", evidence_id=old)

    def test_deduplicated_by_domain(self):
        self.lead()
        for d in ("www.riverside-tutoring.com", "Riverside-Tutoring.com."):
            with self.assertRaisesRegex(MosError, "already a lead"):
                self.lead(domain=d)

    def test_mailbox_providers_and_bad_domains_refused(self):
        for d in ("gmail.com", "https://x.com/a", "localhost", "a b.com"):
            with self.assertRaises(MosError):
                self.lead(domain=d)

    def test_contact_pages_stay_in_the_ignored_folder(self):
        self.lead()
        self.assertTrue(self.ctx.db.execute("SELECT path FROM evidence WHERE kind='lead'").fetchone()["path"].startswith("leads/"))

    def test_erase_removes_the_person_and_blocks_them(self):
        self.owner()
        self.approve_profile()
        self.lead()
        outreach.draft(self.ctx, "acme", self.mail())
        self.stage()
        outreach.erase(self.ctx, "acme", "riverside-tutoring.com", "asked for deletion")
        base = self.ctx.ws("acme")
        left = [p.name for p in base.rglob("*") if p.is_file() and b"partners@riverside" in p.read_bytes()]
        self.assertEqual(left, [])
        dump = "\n".join(self.ctx.db.iterdump())
        self.assertNotIn("partners@riverside", dump)
        self.assertTrue(audit.verify(self.ctx.db)[0])
        with self.assertRaisesRegex(MosError, "opted out"):
            self.lead()

    def test_retention_purge(self):
        self.lead()
        self.assertEqual(outreach.purge(self.ctx, "acme"), {"erased": 0})
        self.ctx.db.execute("UPDATE leads SET created_at=?", (iso(now() - dt.timedelta(days=181)),))
        self.assertEqual(outreach.purge(self.ctx, "acme"), {"erased": 1})
        self.assertEqual(outreach.leads(self.ctx, "acme"), [])

    def test_other_business_sees_nothing(self):
        self.lead()
        self.onboard("beta", "beta-cards.com")
        self.assertEqual(outreach.leads(self.ctx, "beta"), [])
        with self.assertRaisesRegex(MosError, "not a lead of beta"):
            outreach.erase(self.ctx, "beta", "riverside-tutoring.com", "x")


class Outreach(Growth):
    def setUp(self):
        super().setUp()
        self.lead()

    def test_each_send_needs_its_own_signature(self):
        a = self.stage()
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)
        self.assertEqual(self.sent(), 0)
        self.sign("acme", a)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "verified")
        self.age()
        b = self.stage(2, subject="One more thought")
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", b)
        self.assertEqual(self.sent(), 1)

    def test_rejection_prevents_the_send(self):
        a = self.stage()
        self.sign("acme", a)
        approvals.reject(self.ctx, "acme", a, "no")
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)
        self.assertEqual(self.sent(), 0)

    def test_every_stop_event_ends_the_sequence(self):
        for event in sorted(outreach.STOP):
            with self.subTest(event):
                self.ctx.db.execute("DELETE FROM outreach_log")
                self.ctx.db.execute("DELETE FROM suppression")
                self.ctx.db.execute("UPDATE actions SET status='canceled' WHERE type='outreach.email'")
                outreach.record(self.ctx, "acme", "riverside-tutoring.com", "sent")
                self.age()
                b = self.stage(2, subject=f"after {event}")
                self.sign("acme", b)
                outreach.record(self.ctx, "acme", "riverside-tutoring.com", event)
                self.assertEqual(approvals.get(self.ctx, "acme", b)["status"], "canceled")
                with self.assertRaises(MosError):
                    approvals.execute(self.ctx, "acme", b)
                with self.assertRaises(MosError):
                    self.stage(2, subject="again")
        self.assertEqual(self.sent(), 0)

    def _approved(self):
        a = self.stage()
        self.sign("acme", a)
        return a

    def _insert_optout(self):
        self.ctx.db.execute("INSERT INTO suppression VALUES('acme',?,'x',?)", (outreach._key("partners@riverside-tutoring.com"), iso()))

    def test_optout_is_checked_again_at_execution(self):
        a = self._approved()
        self._insert_optout()  # recorded by another process that did not know about this action
        with self.assertRaisesRegex(MosError, "opted out"):
            approvals.execute(self.ctx, "acme", a)
        self.assertEqual(self.sent(), 0)

    def test_optout_between_preflight_and_claim(self):
        a, real = self._approved(), approvals.preflight

        def late(*x):
            m = real(*x)
            self._insert_optout()
            return m
        with mock.patch.object(approvals, "preflight", late), self.assertRaisesRegex(MosError, "opted out"):
            approvals.execute(self.ctx, "acme", a)
        self.assertEqual(self.sent(), 0)

    def test_two_different_first_emails_cannot_both_go(self):
        a, b = self.stage(), self.stage(subject="Another first email")
        for x in (a, b):
            self.sign("acme", x)
        results, gate = [], threading.Barrier(2)

        def go(x):
            c = Ctx(self.tmp)
            try:
                gate.wait()
                results.append(approvals.execute(c, "acme", x)["status"])
            except MosError:
                results.append("refused")
            finally:
                c.close()
        ts = [threading.Thread(target=go, args=(x,)) for x in (a, b)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(results), ["refused", "verified"])
        self.assertEqual(self.sent(), 1)

    def test_an_email_in_flight_blocks_another(self):
        a = self.stage()
        self.ctx.db.execute("UPDATE actions SET status='executing' WHERE id=?", (a,))
        with self.assertRaisesRegex(MosError, "being sent"):
            self.stage(subject="Another first email")

    def test_lost_reply_counts_as_sent(self):
        a = self.stage(simulate="timeout")
        self.sign("acme", a)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "unknown_outcome")
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)
        with self.assertRaisesRegex(MosError, "step must be 2"):
            self.stage(subject="Trying again")
        self.assertEqual(self.sent(), 1)

    def test_definite_failure_does_not_count(self):
        a = self.stage(simulate="reject")
        self.sign("acme", a)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "failed")
        self.stage()

    def test_pace_and_limits(self):
        outreach.record(self.ctx, "acme", "riverside-tutoring.com", "sent")
        with self.assertRaisesRegex(MosError, "wait 4 days"):
            self.stage(2)
        with self.assertRaisesRegex(MosError, "step must be 2"):
            self.stage(3)
        self.age()
        for _ in range(2):
            outreach.record(self.ctx, "acme", "riverside-tutoring.com", "sent")
        self.age()
        with self.assertRaisesRegex(MosError, "at most 3"):
            self.stage(4)

    def test_daily_cap(self):
        self.lead(domain="other-tutors.com")
        for _ in range(10):
            outreach.record(self.ctx, "acme", "other-tutors.com", "sent")
        with self.assertRaisesRegex(MosError, "already went out"):
            self.stage()

    def test_recipient_is_the_published_contact(self):
        with self.assertRaisesRegex(MosError, "published contact"):
            self.stage(to="ceo@riverside-tutoring.com")

    def test_required_parts_of_a_marketing_email(self):
        good = self.mail()["body"]
        for change, why in (({"body": good.replace(ADDRESS, "")}, "postal address"), ({"body": good.replace("unsubscribe", "leave")}, "opt out"),
                            ({"subject": "Re: our chat"}, "pretend"), ({"subject": " "}, "subject"), ({"subject": "a\nBcc: b@c.com"}, "subject"),
                            ({"body": good + " Hi {first_name}"}, "placeholder"), ({"body": good + " Used by 5,000 students."}, "numeric claim")):
            with self.subTest(why), self.assertRaisesRegex(MosError, why):
                outreach.draft(self.ctx, "acme", self.mail(**change))
        self.edit("acme", ADDRESS, "")
        with self.assertRaisesRegex(MosError, "real postal address"):
            outreach.draft(self.ctx, "acme", self.mail())

    def test_draft_is_a_local_file_only(self):
        r = outreach.draft(self.ctx, "acme", self.mail())
        self.assertEqual(r["status"], "manual_required")
        self.assertTrue(r["draft"].startswith("leads/"))
        self.assertEqual(self.sent(), 0)

    def test_domain_optout_covers_the_company(self):
        a = self._approved()
        self.assertEqual(outreach.suppress(self.ctx, "acme", "riverside-tutoring.com", "asked")["canceled_actions"], 1)
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)

    def test_wrong_business_is_blocked(self):
        a = self._approved()
        self.onboard("beta", "beta-cards.com")
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "beta", a)
        self.assertEqual(self.sent(), 0)


class Expiry(Growth):
    def test_expired_action_leaves_the_queue_and_can_be_restaged(self):
        a = self.post()
        real = now()
        with mock.patch.object(approvals, "now", lambda: real + dt.timedelta(hours=80)):
            b = self.post()
        self.assertEqual(approvals.get(self.ctx, "acme", a)["status"], "expired")
        self.assertEqual(approvals.get(self.ctx, "acme", b)["status"], "pending")
        with self.assertRaises(MosError):
            self.sign("acme", a)


class Buffer(Growth):
    """The adapter is registered for these tests only, over a fake transport."""

    def setUp(self):
        super().setUp()
        self.calls, self.reply = [], {"data": {"createPost": {"__typename": "PostActionSuccess", "post": {"id": "p1", "status": "draft"}}}}

        def fake(req):
            self.calls.append(req)
            if "createPost" in req["query"]:
                if isinstance(self.reply, Exception):
                    raise self.reply
                return self.reply
            return {"data": {"post": {"id": "p1", "status": "draft"}}}
        for p in (mock.patch.object(adapters, "ADAPTERS", [adapters.MockSocial, adapters.Buffer]),
                  mock.patch.object(adapters.Buffer, "transport", staticmethod(fake))):
            p.start()
            self.addCleanup(p.stop)
        self.edit("acme", '"mock:acct-1"', '"mock:acct-1", "buffer:chan-1"')
        adapters.add_account(self.ctx, "acme", "buffer", "chan-1", "write")
        self.approve_profile()

    def go(self, **kw):
        a = approvals.stage(self.ctx, "acme", "buffer.post", "chan-1", {"text": "hello", "platform": "tiktok", "ai_generated": True, **kw})
        self.sign("acme", a)
        return a, approvals.execute(self.ctx, "acme", a)

    def creates(self):
        return sum("createPost" in c["query"] for c in self.calls)

    def test_success_is_verified_and_a_draft_by_default(self):
        a, r = self.go()
        self.assertEqual((r["status"], r["receipt"]), ("verified", {"receipt_id": "p1"}))
        i = self.calls[0]["variables"]["input"]
        self.assertEqual((i["channelId"], i["saveToDraft"], i["source"], i["metadata"]["tiktok"]["isAiGenerated"]), ("chan-1", True, f"marketing-os:{a}", True))

    def test_lost_reply_never_double_posts(self):
        self.reply = TimeoutError("no answer")
        a, r = self.go()
        self.assertEqual(r["status"], "unknown_outcome")
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)
        with self.assertRaisesRegex(MosError, "duplicate"):
            self.go()
        self.assertEqual(self.creates(), 1)

    def test_refusals_and_unclear_answers_are_told_apart(self):
        for kind, want in (("InvalidInputError", "failed"), ("LimitReachedError", "failed"), ("UnexpectedError", "unknown_outcome"),
                           ("RestProxyError", "unknown_outcome"), (None, "unknown_outcome")):
            with self.subTest(kind):
                self.reply = {"data": {"createPost": {"__typename": kind, "message": "m"}}} if kind else {"errors": [{"message": "x"}]}
                self.assertEqual(self.go(text=f"post {kind}")[1]["status"], want)

    def test_bad_payload_never_reaches_the_network(self):
        for kw in ({"platform": "myspace"}, {"platform": "youtube"}, {"thumbnail": "x"}, {"text": " "}):
            with self.subTest(kw):
                self.assertEqual(self.go(**kw)[1]["status"], "failed")
        self.assertEqual(self.calls, [])


class BufferShipped(Case):
    def test_not_registered_and_not_connected(self):
        self.assertNotIn(adapters.Buffer, adapters.ADAPTERS)
        self.assertIsNone(adapters.Buffer.transport)
        with self.assertRaises(adapters.DefiniteFailure):
            adapters.Buffer(self.ctx).execute_approved("k", "c", {"text": "x", "platform": "tiktok"})


KIT = """POST KIT
================================================
TIKTOK
================================================

WHEN TO POST
{day}, 6 pm

COVER
tiktok-cover.jpg

--- CAPTION ---
Notes in, boss battle out. Some features are paid.
#studytok #flashcards

--- PINNED COMMENT ---
What should we turn into cards?

--- PROFILE LINK ---
https://acme-cards.com/tools/pdf?utm_source=tiktok&utm_medium=bio&utm_campaign=fight

--- SETTINGS ---
[ ] AI label: Off

================================================
INSTAGRAM
================================================

WHEN TO POST
{day}

COVER
instagram-cover.jpg

--- CAPTION ---
Caption. Plans from $9.99.

--- PINNED COMMENT ---
Hi

--- BIO LINK ---
https://acme-cards.com/tools/pdf?utm_source=instagram&utm_medium=bio&utm_campaign=fight

--- ALT TEXT ---
Alt

--- SETTINGS ---
[ ] AI label: On

================================================
YOUTUBE SHORTS
================================================

WHEN TO POST
{day}

COVER
youtube-cover.jpg

--- TITLE ---
Title

--- DESCRIPTION ---
Text

--- TAGS ---
a, b

--- PINNED COMMENT ---
Hi

--- FIRST LINK ON YOUR CHANNEL ---
https://acme-cards.com/tools/pdf?utm_source=youtube&utm_medium=channel&utm_campaign=fight

--- SETTINGS ---
[ ] AI use: No

================================================
AFTER YOU POST
================================================

--- READY REPLIES ---
Q: Free?
A: Yes.

--- OTHER OPENING LINES TO TEST ---
1. One
"""


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Kit(Growth):
    APPROVED = False

    def setUp(self):
        super().setUp()
        self.d = self.ctx.ws("acme", "assets", "clip")
        (self.d / "post").mkdir(parents=True)
        self.today = dt.date.today()
        t = self.today + dt.timedelta(days=3)
        self.day = f"{t:%A} {t.day} {t:%B}"
        self.repo = self.tmp / "product"
        self.repo.mkdir()
        self.git("init", "-q")
        self.commit("price.ts", "9.99")
        (self.ctx.ws("acme") / "product.toml").write_text(
            f"repo = '{self.repo.as_posix()}'\nref = 'HEAD'\nfacts_ref = '{self.head()}'\nprices = [9.99]\nno_signup_paths = ['/tools/pdf']\n"
            "watch = ['price.ts']\n[paid_features]\n'boss battle' = 'Pro'\n", encoding="utf-8")
        self.scene = {"business_id": "acme", "campaign_id": "clip", "engine": "html-motion", "aspect": "9:16", "duration_sec": 1, "fps": 30,
                      "shots": [{"start": 0, "end": 1, "type": "text", "text": "hi", "evidence": []}], "caption": "c", "alt_text": "a",
                      "audio": {"lines": [{"text": "hi"}]}, "max_paid_usd": 0, "publish": False, "product_ref": self.head(),
                      "cta_url": "https://acme-cards.com/?utm_source=a&utm_medium=b&utm_campaign=c"}
        (self.d / "scene.json").write_text(json.dumps(self.scene))
        self.write(KIT.format(day=self.day))
        for p in ("tiktok", "instagram", "youtube"):
            self.cover(p)

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True, capture_output=True, text=True).stdout

    def commit(self, name, text):
        (self.repo / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def head(self):
        return self.git("rev-parse", "--short=8", "HEAD").strip()

    def cover(self, p, size="1080x1920"):
        subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", f"color=blue:s={size}", "-frames:v", "1",
                        str(self.d / "post" / f"{p}-cover.jpg")], check=True)

    def write(self, text):
        (self.d / "post" / "post-kit.txt").write_text(text, encoding="utf-8")

    def problems(self, old="", new=""):
        self.write(KIT.format(day=self.day).replace(old, new) if old else KIT.format(day=self.day))
        return "; ".join(posting.kit_problems(self.ctx, "acme", "clip"))

    def test_good_kit_passes(self):
        self.assertEqual(self.problems(), "")

    def test_each_mistake_is_named(self):
        wrong = f"{(self.today + dt.timedelta(days=4)):%A} {(self.today + dt.timedelta(days=3)).day} {(self.today + dt.timedelta(days=3)):%B}"
        for old, new, why in (("$9.99", "$8.99", "not a current price"), ("AI label: On", "AI label: Off", "AI voice"),
                              ("utm_source=instagram", "utm_source=tiktok", "utm_source=instagram"), ("youtube&utm_medium=channel&utm_campaign=fight", "youtube&utm_medium=channel&utm_campaign=x", "more than one"),
                              ("https://acme-cards.com/tools/pdf?utm_source=tiktok", "https://evil.example/tools/pdf?utm_source=tiktok", "leaves the business"),
                              ("/tools/pdf?utm_source=tiktok", "/signup?utm_source=tiktok", "needs a signup"), (" Some features are paid.", "", "some features are paid"),
                              ("#studytok #flashcards", "#a #b #c #d #e #f", "6 hashtags"), ("--- TITLE ---\nTitle", "--- TITLE ---\n" + "x" * 101, "limit is 100"),
                              ("--- ALT TEXT ---\nAlt\n", "", "missing ALT TEXT"), ("Caption.", "Loved by 5,000 students.", "numeric claim"),
                              ("Caption.", "TODO", "placeholder"), (self.day, wrong, "not a real upcoming date"), ("--- READY REPLIES ---", "--- X ---", "READY REPLIES")):
            with self.subTest(why):
                self.assertIn(why, self.problems(old, new))

    def test_covers_must_exist_at_the_right_size(self):
        self.cover("tiktok", "720x1280")
        (self.d / "post" / "youtube-cover.jpg").unlink()
        p = self.problems()
        self.assertIn("cover is 720x1280", p)
        self.assertIn("youtube-cover.jpg is missing", p)

    def test_extra_section_links_are_checked_too(self):
        extra = "\n====\nYOUTUBE, WIDE DEMO\n====\n\n--- DESCRIPTION ---\n%s\n"
        good = KIT.format(day=self.day) + extra
        for url, ok in (("https://acme-cards.com/tools/pdf?utm_source=youtube&utm_medium=description&utm_campaign=wide", True),
                        ("https://evil.example/?utm_source=youtube&utm_medium=description&utm_campaign=wide", False), ("https://acme-cards.com/tools/pdf", False)):
            with self.subTest(url):
                self.write(good % url)
                self.assertEqual("WIDE DEMO" in "; ".join(posting.kit_problems(self.ctx, "acme", "clip")), not ok)

    def test_kit_files_do_not_block_staging_but_added_art_needs_rights(self):
        row = {"source": "s", "license": "owner", "commercial_use": True, "attribution": "none", "ai_generated": True}
        (self.d / "rights.json").write_text(json.dumps({"assets": {k: row for k in ("scene.json", "font:x", "voice:x", "music:x", "post/covers.html")}}))
        for f in ("covers.html", "clip.mp4", "package.json", "logo.svg"):
            (self.d / "post" / f).write_text("x")
        with mock.patch.object(creative.registry, "check"), mock.patch.object(creative.registry, "location", return_value=self.tmp), \
                mock.patch.object(creative, "run", return_value=json.dumps({f"{p}-cover": "Notes into cards" for p in ("tiktok", "instagram", "youtube")})):
            creative.covers(self.ctx, "acme", "clip")
        self.assertEqual(creative.rights(self.ctx, "acme", "clip"), ["post/logo.svg: no rights entry"])

    def test_cover_words_are_claim_checked(self):
        (self.d / "post" / "covers.html").write_text("x")
        for text, ok in (("Notes into cards", True), ("Loved by 5,000 students", False)):
            self.cover("tiktok")
            with self.subTest(text), mock.patch.object(creative.registry, "check"), mock.patch.object(creative.registry, "location", return_value=self.tmp), \
                    mock.patch.object(creative, "run", return_value=json.dumps({"tiktok-cover": text})):
                if ok:
                    creative.covers(self.ctx, "acme", "clip")
                else:
                    with self.assertRaisesRegex(MosError, "numeric claim"):
                        creative.covers(self.ctx, "acme", "clip")
                self.assertEqual((self.d / "post" / "tiktok-cover.jpg").exists(), ok)

    def test_campaign_name_is_not_reused(self):
        other = self.ctx.ws("acme", "assets", "older") / "post"
        other.mkdir(parents=True)
        shutil.copy(self.d / "post" / "post-kit.txt", other)
        self.assertIn("already used by older", self.problems())

    def test_package_holds_the_checked_video_and_flags_drift(self):
        with self.assertRaisesRegex(MosError, "run qc first"):
            posting.kit(self.ctx, "acme", "clip")
        v = self.d / "final.mp4"
        v.write_bytes(b"video")
        with mock.patch.object(creative, "passed_qc", lambda *a: {"files": {"assets/clip/final.mp4": "x"}}):
            r = posting.kit(self.ctx, "acme", "clip")
            self.assertEqual(r["status"], "manual_required")
            self.assertEqual((self.d / "post" / "clip.mp4").read_bytes(), b"video")
            self.assertEqual(posting.drift(self.ctx, "acme")["changed"], {})
            self.commit("other.ts", "x")
            self.assertEqual(posting.drift(self.ctx, "acme")["changed"], {})  # not watched
            self.commit("price.ts", "12.99")
            self.assertEqual(posting.drift(self.ctx, "acme")["changed"], {"facts": ["price.ts"], "clip": ["price.ts"]})
            with self.assertRaisesRegex(MosError, "product changed"):
                posting.kit(self.ctx, "acme", "clip")

    def test_drift_refuses_option_injection(self):
        self.edit("acme", "ref = 'HEAD'", "ref = '--output=x'", "product.toml")
        with self.assertRaisesRegex(MosError, "bad ref"):
            posting.drift(self.ctx, "acme")

    def test_results_and_learning(self):
        self.assertIn("insufficient", posting.learn(self.ctx, "acme")["verdict"])
        t0 = iso(now() - dt.timedelta(days=2))
        for i in range(3):
            u = f"https://www.tiktok.com/@acme/video/{i}"
            posting.posted(self.ctx, "acme", "clip", "tiktok", u + "?is_copy=1", f"hook {i}", t0)
            if i < 2:
                posting.result(self.ctx, "acme", u, {"views": 1000, "shares": 10 * i})
        self.assertIn("insufficient data: 2 of 3", posting.learn(self.ctx, "acme")["tiktok"]["verdict"])
        posting.result(self.ctx, "acme", u, {"views": 600, "shares": 30})
        r = posting.learn(self.ctx, "acme")["tiktok"]
        self.assertIn("compare hooks", r["verdict"])
        self.assertEqual([(x["hook"], x["per_1000_views"]["shares"]) for x in r["posts"]], [("hook 2", 50.0), ("hook 1", 10.0), ("hook 0", 0.0)])

    def test_bad_results_refused(self):
        u = "https://www.tiktok.com/@acme/video/1"
        with self.assertRaisesRegex(MosError, "not a youtube link"):
            posting.posted(self.ctx, "acme", "clip", "youtube", u, "h")
        with self.assertRaisesRegex(MosError, "log the post first"):
            posting.result(self.ctx, "acme", u, {"views": 1})
        posting.posted(self.ctx, "acme", "clip", "tiktok", u, "h")
        with self.assertRaisesRegex(MosError, "already logged"):
            posting.posted(self.ctx, "acme", "clip", "tiktok", u, "h")
        for m in ({"views": -1}, {"vibes": 3}, {"views": "many"}, {}):
            with self.subTest(m), self.assertRaises(MosError):
                posting.result(self.ctx, "acme", u, m)


if __name__ == "__main__":
    unittest.main()
