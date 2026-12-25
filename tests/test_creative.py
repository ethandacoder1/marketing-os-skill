"""Creative pipeline: spec, claims, render isolation, QC, rights, packaging. Media tests use small real renders."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from base import HTML, ROOT, Case, approvals, workspace
from mos import creative, kill, registry
from mos.core import MosError

real_location = lambda c, e: ROOT / e["path"]
FILM = """<!doctype html><meta charset=utf-8><body style="margin:0;background:#234"><p data-fit id=a style="position:absolute;left:200px;top:300px;
font:60px sans-serif;color:#fff">Flip the card</p><script>window.seek=t=>{a.style.left=200+t*90+'px'};window.READY=Promise.resolve()</script>"""


@unittest.skipUnless((ROOT / "skills/demo-video/node_modules/playwright").is_dir() and shutil.which("ffmpeg"), "run tools/install.py --video, and install ffmpeg")
class Base(Case):
    def setUp(self):
        super().setUp()
        self.onboard(pages={"/": HTML})
        shutil.copytree(ROOT / "mos" / "render", self.tmp / "mos" / "render")
        self.ev = workspace.evidence_state(self.ctx, "acme")[0]["id"]
        p = mock.patch.object(registry, "location", real_location)
        p.start()
        self.addCleanup(p.stop)
        self.d = self.ctx.ws("acme", "assets", "camp")
        self.d.mkdir()

    def spec(self, **kw):
        s = {"business_id": "acme", "campaign_id": "camp", "engine": "html-motion", "aspect": "9:16", "duration_sec": 1, "fps": 24,
             "shots": [{"start": 0, "end": 1, "type": "t", "text": "Flip the card"}], "caption": "Study.", "alt_text": "A card flips.",
             "cta_url": "https://acme-cards.com/?utm_source=x&utm_medium=y&utm_campaign=camp", "max_paid_usd": 0, "publish": False, **kw}
        (self.d / "scene.json").write_text(json.dumps(s))
        return s

    def refuse(self, why, **kw):
        self.spec(**kw)
        with self.assertRaisesRegex(MosError, why):
            creative.spec(self.ctx, "acme", "camp")

    def tone(self, volume=0.25, rate=48000):
        subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=330:d=3:sample_rate={rate}",
                        "-af", f"volume={volume}", str(self.d / "audio.wav")], check=True)

    def film(self, html=FILM):
        (self.d / "film.html").write_text(html, encoding="utf-8")

    def clip(self, vf="", size="1080x1920", dur=1, src="testsrc2", af="volume=3", rate=48000, fps=24):
        out = self.d / "out"
        out.mkdir(exist_ok=True)
        subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", f"{src}=s={size}:r={fps}:d={dur}", "-f", "lavfi", "-i",
                        f"sine=330:d={dur}", *(["-vf", vf] if vf else []), "-af", af, "-ar", str(rate), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(out / "final.mp4")], check=True)
        self.stamp()

    def stamp(self):
        (self.d / "out" / "render.json").write_text(json.dumps(creative.inputs(self.d)))


class Spec(Base):
    def test_valid(self):
        self.spec()
        creative.spec(self.ctx, "acme", "camp")

    def test_never_publishes_or_pays(self):
        self.refuse("publish must be false", publish=True)
        self.refuse("publish must be false", publish=0)
        self.refuse("max_paid_usd", max_paid_usd=0.25)

    def test_ownership_engine_and_timeline(self):
        self.refuse("different business", business_id="beta")
        self.refuse("cannot produce", engine="veo")
        self.refuse("cannot produce", engine="demo-video")
        self.refuse("duration_sec", duration_sec=600)
        shot = lambda a, b: {"start": a, "end": b, "type": "t", "text": "x"}
        self.refuse("gap or overlap", shots=[shot(0, .4), shot(.5, 1)])
        self.refuse("do not cover", shots=[shot(0, .4)])

    def test_claims_in_every_place_a_viewer_meets_them(self):
        bad = "Trusted by 5,000 students"
        shot = [{"start": 0, "end": 1, "type": "t", "text": bad}]
        for kw in ({"shots": shot}, {"caption": bad}, {"alt_text": bad}, {"brand": bad},
                   {"shots": [{**shot[0], "text": "ok", "kicker": bad}]}, {"audio": {"lines": [{"at": 0, "text": bad}]}},
                   {"audio": {"lines": [{"at": 0, "text": "ok", "say": bad}]}}):
            self.refuse("numeric claim", **kw)
        self.refuse("superlative", caption="The #1 study tool")
        self.refuse("superlative", caption="Guaranteed better grades")

    def test_label_cannot_smuggle_a_claim(self):
        self.refuse("draft label", caption="[owner] Trusted by 5,000 students")

    def test_line_break_cannot_smuggle_a_claim(self):
        self.refuse("numeric claim", caption="Trusted by 5,000\nstudents")

    def test_evidence_must_be_fresh_and_owned(self):
        self.spec(caption="Plans from $9.99", caption_evidence=[self.ev])
        creative.spec(self.ctx, "acme", "camp")
        self.refuse("not in this business", caption="Plans from $9.99", caption_evidence=["ev-0123456789"])

    def test_cta(self):
        self.refuse("not in allowed_domains", cta_url="https://evil.example/?utm_source=x&utm_medium=y&utm_campaign=z")
        self.refuse("missing utm_campaign", cta_url="https://acme-cards.com/?utm_source=x&utm_medium=y")

    def test_campaign_cannot_escape(self):
        for c in ("../beta", "a/b", "", "A", ".."):
            with self.assertRaises(MosError):
                creative.folder(self.ctx, "acme", c)


class Render(Base):
    def test_no_api_key_reaches_a_renderer(self):
        with mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": "x", "GEMINI_API_KEY": "x", "OPENAI_API_KEY": "x", "UPLOAD_POST_API_KEY": "x"}):
            env = creative.clean_env()
        self.assertFalse([k for k in env if "KEY" in k or "TOKEN" in k])
        out = creative.run([sys.executable, "-c", "import os;print([k for k in os.environ if 'KEY' in k])"], self.d, 30)
        self.assertEqual(out.strip(), "[]")

    def test_kill_switch_stops_rendering(self):
        self.spec()
        kill.engage(self.ctx, "acme", "stop")
        with self.assertRaisesRegex(MosError, "kill switch"):
            creative.render(self.ctx, "acme", "camp")

    def test_timeout_and_failure_are_reported(self):
        with self.assertRaisesRegex(MosError, "exceeded 1s"):
            creative.run([sys.executable, "-c", "import time;time.sleep(20)"], self.d, 1)
        with self.assertRaisesRegex(MosError, "failed"):
            creative.run([sys.executable, "-c", "raise SystemExit(3)"], self.d, 30)

    def attempt(self, html):
        self.spec()
        self.film(html)
        self.tone()
        creative.render(self.ctx, "acme", "camp")

    def test_real_render_passes_qc_at_both_aspects(self):
        for aspect in ("9:16", "16:9"):
            self.spec(aspect=aspect)
            self.film()
            self.tone()
            creative.render(self.ctx, "acme", "camp")
            q = creative.qc(self.ctx, "acme", "camp")
            self.assertTrue(q["pass"], q)
            self.assertTrue((self.d / "out" / "sheet.png").is_file())

    def test_film_cannot_add_unchecked_copy(self):
        for extra in ("<p data-fit>Best app ever</p>", "<p>Trusted by everyone</p>", "<style>p::after{content:'Rated top'}</style>"):
            with self.assertRaisesRegex(MosError, "not in scene.json"):
                self.attempt(FILM + extra)

    def test_film_cannot_use_the_network_or_other_files(self):
        for extra in ("<img src=https://example.com/x.png>", "<img src=../../context.md>", "<script>fetch('https://example.com')</script>"):
            with self.assertRaisesRegex(MosError, "blocked request"):
                self.attempt(FILM + extra)
            self.assertFalse((self.d / "out" / "final.mp4").exists())

    def test_layout_nondeterminism_and_script_errors_fail(self):
        with self.assertRaisesRegex(MosError, "overflow"):
            self.attempt(FILM.replace("left:200px", "left:980px").replace("200+t*90", "980"))
        with self.assertRaisesRegex(MosError, "deterministic"):
            self.attempt(FILM.replace("200+t*90", "200+Math.random()*500"))
        with self.assertRaisesRegex(MosError, "boom"):
            self.attempt(FILM + "<script>throw new Error('boom')</script>")

    def test_missing_audio_fails(self):
        self.spec()
        self.film()
        with self.assertRaisesRegex(MosError, "audio.wav missing"):
            creative.render(self.ctx, "acme", "camp")

    def test_carousel(self):
        self.spec(engine="carousel", aspect="4:5", shots=[{"type": "hook", "text": "Flip it"}, {"type": "cta", "text": "Try it"}])
        creative.render(self.ctx, "acme", "camp")
        self.assertTrue(creative.qc(self.ctx, "acme", "camp")["pass"])
        self.assertEqual(len(list((self.d / "out").glob("slide-*.png"))), 2)

    def test_demo_script_is_checked(self):
        base = {"url": "https://acme-cards.com/", "scenes": [{"id": "a", "voice": "Flip the card", "actions": []}]}
        for change, why in (({"url": "https://evil.example/"}, "allowed_domains"),
                            ({"scenes": [{"id": "a", "voice": "Flip the card", "actions": [{"eval": "1"}]}]}, "page JavaScript"),
                            ({"scenes": [{"id": "a", "voice": "Flip the card", "actions": [{"goto": "https://evil.example/"}]}]}, "allowed_domains"),
                            ({"scenes": [{"id": "a", "voice": "Used by everyone"}]}, "never claim-checked"),
                            ({"scenes": [{"id": "a", "voice": "Flip the card", "card": {"title": "Best ever"}}]}, "never claim-checked")):
            self.spec(engine="demo-video", aspect="16:9")
            (self.d / "scenes.json").write_text(json.dumps({**base, **change}))
            with self.assertRaisesRegex(MosError, why):
                creative.render(self.ctx, "acme", "camp")


class Qc(Base):
    def check(self, why, **kw):
        self.spec()
        self.clip(**kw)
        q = creative.qc(self.ctx, "acme", "camp")
        self.assertFalse(q["pass"])
        self.assertIn(why, " ".join(q["fails"]))

    def test_defects_are_caught(self):
        self.check("size", size="1920x1080")
        self.check("duration", dur=3)
        self.check("fps", fps=30)
        self.check("audio aac 44100", rate=44100)
        self.check("loudness", af="volume=0.01")
        self.check("true peak", af="volume=20,alimiter=limit=1:level=0")
        self.check("black from", src="color", vf="drawbox=c=black:t=fill")

    def test_stale_render_fails(self):
        self.spec()
        self.film()
        self.clip(af="volume=1.6")
        self.assertTrue(creative.qc(self.ctx, "acme", "camp")["pass"])
        for change in (lambda: self.spec(caption="New words."), lambda: self.film(FILM + " "), lambda: (self.d / "new.png").write_bytes(b"x"),
                       lambda: (self.d / "out" / "render.json").unlink(), lambda: (self.d / "out" / "render.json").write_text("{")):
            self.stamp()
            change()
            q = creative.qc(self.ctx, "acme", "camp")
            self.assertIn("stale", " ".join(q["fails"]))

    def test_nothing_rendered(self):
        self.spec()
        with self.assertRaisesRegex(MosError, "nothing rendered"):
            creative.qc(self.ctx, "acme", "camp")


class Package(Base):
    SEEN = "Looked at all sixteen frames and listened once; text is legible."

    def setUp(self):
        super().setUp()
        self.spec()
        self.film()
        self.clip(af="volume=1.6")
        self.ok = {"source": "s", "license": "l", "commercial_use": True, "attribution": "a", "ai_generated": False}
        self.rights()
        self.q = creative.qc(self.ctx, "acme", "camp")
        self.assertTrue(self.q["pass"], self.q)

    def rights(self, **kw):
        rows = {"film.html": self.ok, "font:x": self.ok, "voice:none": self.ok, "music:none": self.ok, **kw}
        (self.d / "rights.json").write_text(json.dumps({"assets": {k: v for k, v in rows.items() if v}}))

    def package(self, seen=SEEN):
        return creative.package(self.ctx, "acme", "camp", seen)

    def refuse(self, why, seen=SEEN):
        with self.assertRaisesRegex(MosError, why):
            self.package(seen)
        self.assertEqual(self.ctx.db.execute("SELECT COUNT(*) FROM actions").fetchone()[0], 0)

    def test_stages_a_manifest_the_owner_must_sign(self):
        a = self.package()["action"]
        m = json.loads(approvals.get(self.ctx, "acme", a)["manifest"])
        self.assertIn("assets/camp/out/final.mp4", m["asset_hashes"])
        with self.assertRaises(MosError):
            approvals.execute(self.ctx, "acme", a)
        self.owner()
        self.sign("acme", a)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "verified")
        self.assertEqual(self.ctx.db.execute("SELECT status FROM assets").fetchone()[0], "approved")

    def test_file_swapped_after_signature(self):
        a = self.package()["action"]
        self.owner()
        self.sign("acme", a)
        (self.d / "out" / "final.mp4").write_bytes(b"other")
        with self.assertRaisesRegex(MosError, "asset changed"):
            approvals.execute(self.ctx, "acme", a)

    def test_review_must_say_something(self):
        self.refuse("describe what you saw", "looks good")

    def test_failed_or_missing_qc(self):
        (self.d / "out" / "qc.json").write_text(json.dumps({**self.q, "pass": False, "fails": ["x"]}))
        self.refuse("QC failed")
        (self.d / "out" / "qc.json").unlink()
        self.refuse("run qc first")

    def test_render_or_spec_changed_after_qc(self):
        self.spec(caption="Different.")
        self.refuse("changed after QC")
        self.spec()
        (self.d / "out" / "final.mp4").write_bytes(b"other")
        self.refuse("changed after QC")

    def test_rights(self):
        self.rights(**{"film.html": {**self.ok, "commercial_use": False}})
        self.refuse("commercial use is not confirmed")
        self.rights(**{"voice:none": None})
        self.refuse("voice:")
        self.rights()
        (self.d / "song.mp3").write_bytes(b"x")
        self.refuse("song.mp3: no rights entry")
        (self.d / "song.mp3").unlink()
        (self.d / "rights.json").unlink()
        self.refuse("unreadable")


if __name__ == "__main__":
    unittest.main()
