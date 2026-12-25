"""Signed-in capture must not be able to change the owner's account. Uses a throwaway local server and Chrome profile."""
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from base import HTML, ROOT, Case
from mos import creative, kill
from mos.core import MosError

HOME = ROOT / "skills/demo-video"
PAGE = """<h1 id=s></h1><button id=w onclick="fetch('/save',{method:'POST',body:1});navigator.sendBeacon('/beacon',1);
fetch('/p',{method:'PATCH'}).catch(()=>0);fetch('/d',{method:'DELETE'}).catch(()=>0);new WebSocket('ws://'+location.host+'/ws');w.textContent='done'">rate card</button>
<button id=d>Delete deck</button><button id=u>Upgrade now</button><form action=/form method=post><button id=f>Next</button></form>
<a id=out href=https://example.com/>leave</a><p id=m>me@example.com</p><p id=n>Jane Owner</p><p>help@x.test</p>"""


@unittest.skipUnless((HOME / "node_modules/playwright").is_dir(), "demo-video is not installed")
class Recorder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.hits = tempfile.mkdtemp(prefix="cap-"), []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.headers.get("Upgrade"):
                    cls.hits.append("WS")
                if self.path == "/auth":
                    body = "<h1>sign in</h1>"
                elif self.path == "/needs-login":
                    self.send_response(302)
                    self.send_header("Location", "/auth")
                    return self.end_headers()
                else:
                    body = PAGE
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(body.encode())

            def write(self):
                cls.hits.append(f"{self.command} {self.path}")
                self.send_response(200)
                self.end_headers()
            do_POST = do_PATCH = do_PUT = do_DELETE = write

        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)  # a free port: never assume one
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.addClassCleanup(cls.srv.shutdown)

    def go(self, steps, allow=None, **kw):
        f, out = Path(self.tmp, "s.json"), Path(self.tmp, "out")
        f.write_text(json.dumps({"base": f"http://127.0.0.1:{self.srv.server_port}", "settle": 200, "steps": [{"goto": "/app"}, *steps], **kw}))
        r = subprocess.run([shutil.which("node"), str(ROOT / "mos/render/app.mjs"), str(HOME), str(Path(self.tmp, "p")), str(f), str(out), "x.test", json.dumps(allow or {})],
                           capture_output=True, text=True, env={**os.environ, "MOS_CAPTURE_TEST": "1"}, timeout=90)
        return r.returncode, r.stdout + r.stderr

    MASK = {"mask": ["#m"]}

    def test_a_local_app_is_filmed_but_other_ports_and_writes_are_not(self):
        f, out, me = Path(self.tmp, "l.json"), Path(self.tmp, "outl"), f"http://127.0.0.1:{self.srv.server_port}"
        env = {k: v for k, v in os.environ.items() if k != "MOS_CAPTURE_TEST"}

        def go(origin):
            f.write_text(json.dumps({"base": me, "settle": 200, "private": [], "mask": ["#m"], "steps": [{"goto": "/app", "click": "#w", "shot": "a"}]}))
            r = subprocess.run([shutil.which("node"), str(ROOT / "mos/render/app.mjs"), str(HOME), str(Path(self.tmp, "pl")), str(f), str(out), "x.test", "{}", origin],
                               capture_output=True, text=True, env=env, timeout=90)
            return r.returncode, r.stdout + r.stderr
        self.hits.clear()
        code, log = go(me)
        self.assertEqual(code, 0, log)
        self.assertEqual(self.hits, [])
        self.assertIn("outside allowed_domains", go("http://127.0.0.1:1")[1])
        self.assertIn("outside allowed_domains", go("")[1])

    def test_no_write_of_any_kind_reaches_the_server(self):
        code, log = self.go([{"click": "#w"}, {"wait_for": {"text": "done"}}, {"shot": "a"}], **self.MASK)
        self.assertEqual(code, 0, log)
        self.assertEqual(self.hits, [])
        for m in ("POST", "PATCH", "DELETE"):
            self.assertIn(m, log)
        self.go([{"click": "#f"}], **self.MASK)
        self.assertEqual(self.hits, [])

    def url(self, path):
        return f"http://127.0.0.1:{self.srv.server_port}{path}"

    def exception(self, steps, **allow):
        self.hits.clear()
        code, log = self.go(steps, allow=allow, **self.MASK)
        hits = list(self.hits)
        self.hits.clear()
        return hits, log

    def test_exceptions_are_exact(self):
        click = [{"click": "#w", "pause": 500}]
        self.assertEqual(self.exception(click, always=[self.url("/save")])[0], ["POST /save"])  # not /beacon, PATCH or DELETE
        for near in ("/sav", "/save/", "/SAVE", "/p", "/d", "/save?x=1", "/"):
            self.assertEqual(self.exception(click, always=[self.url(near)])[0], [], near)

    def test_once_needs_an_armed_step_and_works_one_time(self):
        click, once = {"click": "#w", "pause": 500}, [self.url("/save")]
        self.assertEqual(self.exception([click], once=once)[0], [])
        self.assertEqual(self.exception([{**click, "allow_once": True}, click], once=once)[0], ["POST /save"])
        self.assertEqual(self.exception([{**click, "allow_once": True}] * 3, once=once)[0], ["POST /save"])

    def test_risky_buttons_are_refused(self):
        for b in ("#d", "#u"):
            code, log = self.go([{"click": b}])
            self.assertEqual(code, 2)
            self.assertIn("refused to click", log)

    def test_private_text_stops_the_shot(self):
        self.assertIn("1 address(es)", self.go([{"shot": "a"}])[1])
        self.assertIn("1 listed term", self.go([{"shot": "a"}], private=["jane owner"], **self.MASK)[1])
        self.assertEqual(self.go([{"shot": "a"}], private=["jane owner"], mask=["#m", "#n"])[0], 0)

    def test_burst_frames_are_deleted_when_the_privacy_check_fails(self):
        out = Path(self.tmp, "out")
        self.assertEqual(self.go([{"burst": 3, "shot": "ok"}], **self.MASK)[0], 0)
        self.assertEqual(len(list(out.glob("ok-b*.jpg"))), 3)
        self.assertEqual(self.go([{"burst": 3, "shot": "leak"}])[0], 2)
        self.assertEqual(list(out.glob("leak*")), [])

    def test_leaving_the_domain_or_being_signed_out_stops(self):
        self.assertIn("outside allowed_domains", self.go([{"goto": "https://example.com/"}])[1])
        self.assertNotEqual(self.go([{"click": "#out"}, {"shot": "a"}], **self.MASK)[0], 0)
        self.assertIn("not signed in", self.go([{"goto": "/needs-login"}])[1])


class Wrapper(Case):
    def setUp(self):
        super().setUp()
        self.onboard(pages={"/": HTML})
        self.d = self.ctx.ws("acme", "assets", "camp")
        self.d.mkdir()

    def test_refusals(self):
        with mock.patch.dict(os.environ, {"MOS_PROFILE_DIR": str(self.tmp / "none")}):
            with self.assertRaisesRegex(MosError, "not found"):
                creative.capture(self.ctx, "acme", "camp")
            with self.assertRaisesRegex(MosError, "escapes|not found"):
                creative.capture(self.ctx, "acme", "camp", "../../business.toml")
            (self.d / "shots.json").write_text('{"base": "https://evil.example", "steps": []}')
            with self.assertRaisesRegex(MosError, "allowed_domains"):
                creative.capture(self.ctx, "acme", "camp")
            (self.d / "shots.json").write_text('{"base": "https://acme-cards.com", "steps": []}')
            with self.assertRaisesRegex(MosError, "no signed-in profile"):
                creative.capture(self.ctx, "acme", "camp")

    def test_login_window_only_opens_the_owners_site_and_respects_kill(self):
        self.edit("acme", 'allowed_domains = ["acme-cards.com"]', 'allowed_domains = ["127.0.0.1"]')
        with mock.patch.object(creative.subprocess, "Popen") as opened, self.assertRaises(MosError):
            creative.app_login(self.ctx, "acme")
        opened.assert_not_called()
        kill.engage(self.ctx, "acme", "stop")
        for f in (lambda: creative.app_login(self.ctx, "acme"), lambda: creative.capture(self.ctx, "acme", "camp")):
            with self.assertRaisesRegex(MosError, "kill switch"):
                f()

    def test_exceptions_must_be_one_exact_url_and_are_part_of_the_signed_profile(self):
        (self.d / "shots.json").write_text('{"base": "https://acme-cards.com", "steps": []}')
        real = lambda c, e: ROOT / e["path"]
        self.edit("acme", "[modules]", "capture_posts = []\n[modules]")
        before = creative.workspace.profile_hash(self.ctx, "acme")
        (self.tmp / "prof" / "acme").mkdir(parents=True)
        for bad in ("https://x.co/.*", "http://x.co/a", "*", "https://x.co/a?b=1", "https://x.co"):
            t = self.ctx.ws("acme", "business.toml")
            keep = t.read_text()
            t.write_text(keep.replace("capture_posts = []", f'capture_posts = ["{bad}"]'))
            self.assertNotEqual(creative.workspace.profile_hash(self.ctx, "acme"), before)
            with mock.patch.dict(os.environ, {"MOS_PROFILE_DIR": str(self.tmp / "prof")}), mock.patch.object(creative.registry, "location", real):
                with self.assertRaisesRegex(MosError, "exact https URL", msg=bad):
                    creative.capture(self.ctx, "acme", "camp")
            t.write_text(keep)

    def test_test_mode_cannot_reach_production(self):
        with mock.patch.dict(os.environ, {"MOS_CAPTURE_TEST": "1"}):
            self.assertNotIn("MOS_CAPTURE_TEST", creative.clean_env())

    def test_profile_lives_outside_the_project(self):
        self.assertNotIn(ROOT, creative.profile_dir("acme").parents)

