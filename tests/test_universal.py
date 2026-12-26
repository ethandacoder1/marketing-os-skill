"""It has to work for any project: no website, an app on this machine, links to a store, other platforms, unusual requests."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from base import HTML, ROOT, Case
from mos import __version__, creative, fetch, kill, posting, registry, sources, workspace
from mos.core import MosError

ABOUT = "A Saturday pottery class for beginners in a small studio"


class NoWebsite(Case):
    def setUp(self):
        super().setUp()
        self.r = workspace.onboard(self.ctx, "potter", about=ABOUT)

    def test_a_sentence_is_enough_and_is_kept_as_the_owners_words(self):
        self.assertEqual((self.r["domain"], self.r["evidence"]), ("", 1))
        self.assertNotIn("Product", self.r["missing_context"])
        self.assertIn(f"[owner] {ABOUT} (ev:ev-", self.ctx.ws("potter", "context.md").read_text())
        self.assertEqual(workspace.evidence_state(self.ctx, "potter")[0]["state"], "fresh")

    def test_nothing_to_go_on_is_refused_and_leaves_nothing_behind(self):
        for about in (None, "", "my app"):
            with self.assertRaisesRegex(MosError, "website, or --about"):
                workspace.onboard(self.ctx, "ghost", about=about)
        self.assertFalse(self.ctx.ws("ghost").exists())

    def test_daily_run_never_touches_the_network(self):
        def boom(*a):
            raise AssertionError("fetched something")
        r = workspace.daily(self.ctx, "potter", fetcher=boom)
        self.assertEqual((r["state"], r["blockers"]), ("verified", []))

    def test_unusual_requests_get_the_general_workflow(self):
        r = registry.route(self.ctx, "potter", "name my studio cat")
        self.assertEqual((r["intent"], r["primary"]), ("general", None))

    def test_projects_stay_separate(self):
        self.onboard()
        self.assertNotIn("pottery", self.ctx.ws("acme", "context.md").read_text())

    def scene(self, **kw):
        d = self.ctx.ws("potter", "assets", "spin")
        d.mkdir(exist_ok=True)
        s = {"business_id": "potter", "campaign_id": "spin", "engine": "html-motion", "aspect": "1:1", "duration_sec": 4, "fps": 30, "max_paid_usd": 0,
             "publish": False, "caption": "Clay on a Saturday", "alt_text": "A bowl on a wheel", "cta_url": "", "shots": [{"start": 0, "end": 4, "type": "a", "text": "Make a bowl"}], **kw}
        (d / "scene.json").write_text(json.dumps(s))
        return creative.spec(self.ctx, "potter", "spin")

    def test_a_video_needs_no_link_until_there_is_one_to_give(self):
        self.assertEqual(self.scene()["cta_url"], "")
        for aspect in ("4:5", "9:16", "16:9"):
            self.scene(aspect=aspect)
        self.edit("potter", "link_domains = []", 'link_domains = ["apps.apple.com"]')
        with self.assertRaises(MosError):
            self.scene()
        self.scene(cta_url="https://apps.apple.com/app/id1")
        with self.assertRaisesRegex(MosError, "not in allowed_domains or link_domains"):
            self.scene(cta_url="https://evil.example/")

    def test_claims_are_still_checked(self):
        with self.assertRaisesRegex(MosError, "claims"):
            self.scene(caption="Loved by 5000 students")

    def test_login_window_has_somewhere_to_go(self):
        with self.assertRaisesRegex(MosError, "no website or local_app"):
            creative.app_login(self.ctx, "potter")


class LocalApp(Case):
    def setUp(self):
        super().setUp()
        self.onboard(pages={"/": HTML})
        self.d = self.ctx.ws("acme", "assets", "camp")
        self.d.mkdir()
        self.seen = []
        for p in (mock.patch.object(creative, "run", lambda args, d, t: self.seen.append(args) or "{}"), mock.patch.object(registry, "check"),
                  mock.patch.dict(os.environ, {"MOS_PROFILE_DIR": str(self.tmp / "prof")})):
            p.start()
            self.addCleanup(p.stop)

    def shoot(self, base, **kw):
        (self.d / "shots.json").write_text(json.dumps({"base": base, "steps": [], **kw}))
        creative.capture(self.ctx, "acme", "camp")
        return self.seen[-1]

    def local(self, url="http://localhost:5173"):
        self.edit("acme", "link_domains = []", f'local_app = "{url}"\nlink_domains = []')

    def test_only_the_listed_address_on_this_machine(self):
        with self.assertRaises(MosError):
            self.shoot("http://localhost:5173")
        self.local()
        self.assertEqual(self.shoot("http://localhost:5173")[-1], "http://localhost:5173")
        with self.assertRaises(MosError):
            self.shoot("http://localhost:9999")

    def test_local_app_cannot_be_another_computer(self):
        for bad in ("http://192.168.1.4:80", "https://example.com", "http://localhost.evil.example:80", "http://localhost"):
            with self.assertRaisesRegex(MosError, "local_app must look like"):
                fetch.local_app({"local_app": bad})

    def test_filming_the_live_site_cannot_wander_onto_this_machine(self):
        self.local()
        self.assertEqual(self.shoot("https://acme-cards.com", signed_in=False)[-1], "")

    def test_public_pages_need_no_sign_in_and_never_borrow_the_owners(self):
        (self.tmp / "prof" / "acme").mkdir(parents=True)
        self.assertIn("visitor", self.shoot("https://acme-cards.com", signed_in=False)[3])
        self.assertEqual(Path(self.shoot("https://acme-cards.com")[3]), self.tmp / "prof" / "acme")

    def test_a_write_exception_can_name_the_local_app_only(self):
        self.edit("acme", "link_domains = []", 'capture_posts = ["http://localhost:5173/api/log"]\nlink_domains = []')
        with self.assertRaisesRegex(MosError, "exact https URL"):
            self.shoot("https://acme-cards.com", signed_in=False)
        self.local()
        self.shoot("http://localhost:5173")
        with self.assertRaisesRegex(MosError, "exact https URL"):
            self.shoot("https://acme-cards.com", signed_in=False)


class Modules(Case):
    def test_owner_asked_work_is_switched_on_but_never_ads(self):
        self.onboard()
        with self.assertRaisesRegex(MosError, "module acme seo on"):
            registry.route(self.ctx, "acme", "seo audit")
        self.assertTrue(workspace.module(self.ctx, "acme", "seo", True)["modules"]["seo"])
        self.assertFalse(workspace.module(self.ctx, "acme", "seo", False)["modules"]["seo"])
        for bad in ("ads", "evil", "id"):
            with self.assertRaises(MosError):
                workspace.module(self.ctx, "acme", bad, True)
        self.assertFalse(self.ctx.business_config("acme")["modules"]["ads"])


class Sources(unittest.TestCase):
    """It looks up what this computer already knows before asking the owner."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.h, code = Path(tmp.name, "home"), Path(tmp.name, "work", "code")
        for name, remote in (("site", "git@github.com:me/my-harbor-log.git"), ("other", "https://ghp_%s@github.com/me/other.git" % ("a" * 30)), ("plain", None)):
            (code / name / ".git").mkdir(parents=True)
            (code / name / ".git" / "config").write_text(f'[remote "origin"]\n\turl = {remote}\n' if remote else "")
        (code / "plain" / "README.md").write_text("# My Harbor Log helper")
        mem = self.h / ".claude/projects/p/memory"
        mem.mkdir(parents=True)
        (mem / "log.md").write_text("---\nname: log\ndescription: HarborLog ships pools\n---\nSECRETBODY")
        (mem / "cards.md").write_text("---\nname: cards\ndescription: about flash cards\n---\n")
        (mem / "MEMORY.md").write_text("- HarborLog")
        (self.h / ".claude.json").write_text(json.dumps({"projects": {str(code / "other"): {}}, "oauthAccount": {"token": "PRIVATE"}}))
        p = mock.patch.dict(os.environ, {"MOS_HOME": str(self.h)})
        p.start()
        self.addCleanup(p.stop)

    def test_finds_code_and_notes_by_any_spelling(self):
        for name in ("HarborLog", "https://www.harborlog.com/pools", "harbor log", "harborlog.com"):
            r = sources.find([name])
            self.assertEqual([Path(x["path"]).name for x in r["code"]], ["site", "plain"], name)
            self.assertEqual([x["about"] for x in r["memory"]], ["HarborLog ships pools"], name)

    def test_returns_places_not_contents_and_no_secrets(self):
        text = json.dumps(sources.find(["harborlog", "other"]))
        for bad in ("SECRETBODY", "PRIVATE", "ghp_", "flash cards"):
            self.assertNotIn(bad, text)
        self.assertIn("me/other", text)

    def test_unknown_or_unreadable_is_not_an_error(self):
        self.assertFalse(sources.find(["never heard of it"])["found"])
        (self.h / ".claude.json").write_text("{broken")
        self.assertEqual(sources.find(["harborlog"])["code"], [])
        with self.assertRaises(MosError):
            sources.find(["a"])


class Install(unittest.TestCase):
    def test_launcher_points_at_this_folder_and_spares_other_skills(self):
        with tempfile.TemporaryDirectory() as d:
            run = lambda: subprocess.run([sys.executable, str(ROOT / "tools/install.py"), "--home", d], capture_output=True, text=True)
            self.assertEqual(run().returncode, 0)
            f = Path(d, ".claude/skills/marketing-os/SKILL.md")
            text = f.read_text(encoding="utf-8")
            self.assertIn(ROOT.as_posix() + ("/mos.cmd" if sys.platform == "win32" else "/mos.sh"), text)
            self.assertNotIn("{{", text)
            self.assertTrue(Path(d, ".claude/agents/mos-qa.md").is_file())
            self.assertEqual(run().returncode, 0)
            f.write_text("someone else's skill")
            self.assertNotEqual(run().returncode, 0)
            self.assertEqual(f.read_text(), "someone else's skill")

    def test_asking_for_help_installs_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(ROOT / "tools/install.py"), "--help"], capture_output=True, text=True, cwd=d)
            self.assertEqual((r.returncode, list(Path(d).iterdir())), (0, []))
            r = subprocess.run([sys.executable, str(ROOT / "tools/install.py"), "--data", str(Path(d, "nowhere")), "--home", d], capture_output=True, text=True, cwd=d)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_the_plugin_is_the_same_skill(self):
        spec = importlib.util.spec_from_file_location("plugin_tool", ROOT / "tools" / "plugin.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        text = (ROOT / "plugin/marketing-os/SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(text, m.build(), "run: python tools/plugin.py")
        self.assertNotIn("{{", text)
        p = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(p["version"], __version__)
        for f in p["agents"] + p["skills"]:
            self.assertTrue((ROOT / f).exists(), f)
        for f in ("launcher/SKILL.md", "plugin/marketing-os/SKILL.md", ".claude/settings.json"):  # the guard stands in front of Buffer however the skill is installed
            self.assertRegex((ROOT / f).read_text(encoding="utf-8"), r"mcp__\.\*\[Bb\]uffer(?s:.*)(?:tools/guard\.py|mos\.sh\\?\"? guard)", f)


class Platforms(Case):
    def setUp(self):
        super().setUp()
        self.onboard()

    def test_defaults_and_choice(self):
        self.assertEqual(list(posting.platforms(self.ctx, "acme")), ["tiktok", "instagram", "youtube"])
        self.edit("acme", "link_domains = []", 'platforms = ["linkedin", "x"]\nlink_domains = []')
        self.assertEqual(list(posting.platforms(self.ctx, "acme")), ["linkedin", "x"])
        self.edit("acme", '"x"]', '"myspace"]')
        with self.assertRaisesRegex(MosError, "unknown platform myspace"):
            posting.platforms(self.ctx, "acme")

    def test_links(self):
        cfg = {"allowed_domains": ["a.com"], "link_domains": ["www.eventbrite.com"]}
        self.assertTrue(fetch.assert_link("https://www.a.com/x", cfg))
        self.assertFalse(fetch.assert_link("https://eventbrite.com/e/1", cfg))
        for bad in ("https://a.com.evil.example/", "http://a.com/", "https://b.com/"):
            with self.assertRaises(MosError):
                fetch.assert_link(bad, cfg)


if __name__ == "__main__":
    unittest.main()
