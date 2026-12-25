"""Code-first creative: validate a scene spec, render locally, QC the file, check rights, package for approval.

Renderers run without any API key in their environment, so a local render cannot become a paid one."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import adapters, approvals, audit, fetch, kill, registry, workspace
from .core import MosError, iso, sha_file
from .db import tx

SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080)}
ENGINES = {"demo-video": {"16:9"}, "html-motion": {"16:9", "9:16", "1:1", "4:5"}, "carousel": {"4:5"}}
KEEP_ENV = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME", "HOMEDRIVE", "HOMEPATH", "USERPROFILE",
            "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "LANG")
CAMPAIGN = re.compile(r"[a-z0-9][a-z0-9-]{1,40}")


def clean_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV}
    return {**env, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}


def run(args: list[str], cwd: Path, timeout: int) -> str:
    try:
        r = subprocess.run(args, cwd=cwd, env=clean_env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise MosError(f"not installed: {args[0]}") from None
    except subprocess.TimeoutExpired:
        raise MosError(f"{Path(args[0]).name} exceeded {timeout}s and was stopped") from None
    if r.returncode:
        raise MosError(f"{Path(args[0]).name} failed ({r.returncode}): {(r.stdout + r.stderr)[-900:]}")
    return r.stdout + r.stderr


def tool(name: str) -> str:
    p = shutil.which(name)
    if not p:
        raise MosError(f"{name} is not installed")
    return p


def folder(ctx, bid: str, campaign: str) -> Path:
    if not CAMPAIGN.fullmatch(campaign):
        raise MosError(f"invalid campaign id {campaign!r}")
    ctx.require_business(bid)
    return ctx.ws(bid, "assets", campaign)


# ---------- spec ----------

def spec(ctx, bid: str, campaign: str) -> dict:
    d = folder(ctx, bid, campaign)
    try:
        s = json.loads((d / "scene.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise MosError(f"scene.json unreadable: {e}") from None
    need = {"business_id", "campaign_id", "engine", "aspect", "shots", "max_paid_usd", "publish", "caption", "alt_text", "cta_url"}
    if need - set(s):
        raise MosError(f"scene.json missing: {', '.join(sorted(need - set(s)))}")
    if (s["business_id"], s["campaign_id"]) != (bid, campaign):
        raise MosError("scene.json belongs to a different business or campaign")
    if s["engine"] not in ENGINES or s["aspect"] not in ENGINES[s["engine"]]:
        raise MosError(f"engine {s['engine']!r} cannot produce {s['aspect']!r}")
    if s["publish"] is not False:
        raise MosError("publish must be false: rendering never publishes")
    if s["max_paid_usd"] != 0:
        raise MosError("no paid engine is available; max_paid_usd must be 0")
    if s["engine"] != "carousel":
        if not isinstance(s.get("duration_sec"), (int, float)) or not 0 < s["duration_sec"] <= 180 or s.get("fps") not in (24, 25, 30, 60):
            raise MosError("video needs duration_sec in (0, 180] and fps of 24, 25, 30 or 60")
        t = 0.0
        for i, x in enumerate(s["shots"]):
            if abs(x["start"] - t) > 0.01 or x["end"] <= x["start"]:
                raise MosError(f"shot {i} leaves a gap or overlap at {t}s")
            t = x["end"]
        if abs(t - s["duration_sec"]) > 0.01:
            raise MosError("shots do not cover duration_sec")
    problems = claims(ctx, bid, s)
    if problems:
        raise MosError("claims: " + "; ".join(problems))
    cfg = ctx.business_config(bid)
    if not s["cta_url"] and not cfg["allowed_domains"] and not cfg.get("link_domains"):
        return s  # nowhere to send people yet
    own = fetch.assert_link(s["cta_url"], cfg)
    q = parse_qs(urlsplit(s["cta_url"]).query)
    gap = [k for k in ("utm_source", "utm_medium", "utm_campaign") if k not in q]
    if own and gap:
        raise MosError(f"cta_url missing {', '.join(gap)}")
    return s


def claims(ctx, bid: str, s: dict) -> list[str]:
    """Every word a viewer reads or hears goes through the same claim rules as any other draft."""
    known = {e["id"]: e["state"] for e in workspace.evidence_state(ctx, bid)}
    lines = [(x.get("text", ""), x.get("evidence", [])) for x in s["shots"]] + [(s["caption"], s.get("caption_evidence", [])), (s["alt_text"], [])]
    lines += [(x.get("kicker", ""), x.get("evidence", [])) for x in s["shots"]] + [(s.get("brand", ""), [])]
    for x in s.get("audio", {}).get("lines", []):  # "say" is what the voice really speaks, so it is checked too
        lines += [(x["text"], x.get("evidence", [])), (x.get("say", ""), x.get("evidence", []))]
    out = []
    for text, ev in lines:
        refs = " ".join(f"(ev:{e})" for e in ev)
        out += [f"{x} in {text[:50]!r}" for x in workspace.check_text(" ".join(text.split()) + " " + refs, known)]
        if re.search(r"\[(hypothesis|estimated|proposal|owner|gap|budget)\]", text, re.I):
            out.append(f"draft label in published text {text[:50]!r}")  # a label must not smuggle a claim past the check
    return out


# ---------- signed-in capture of the owner's real app ----------

def profile_dir(bid: str) -> Path:
    """A Chrome profile per business, outside the project. Only the owner types credentials into it."""
    return Path(os.environ.get("MOS_PROFILE_DIR") or Path.home() / ".marketing-os-profiles") / bid


def app_login(ctx, bid: str, path: str | None = None) -> dict:
    """Opens ordinary Chrome, with no automation attached, for the owner to sign in by hand."""
    kill.check(ctx, bid)
    cfg = ctx.business_config(bid)
    path = (path or cfg.get("login_path", "/")).lstrip("/")
    local = fetch.local_app(cfg)
    if not local and not cfg["allowed_domains"]:
        raise MosError("no website or local_app in business.toml to sign in to")
    url = f"{local}/{path}" if local else fetch.assert_allowed(f"https://{cfg['allowed_domains'][0]}/{path}", cfg["allowed_domains"])
    chrome = next((p for p in (Path(os.environ.get(v, ""), "Google/Chrome/Application/chrome.exe") for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"))
                   if p.is_file()), None) or shutil.which("google-chrome") or shutil.which("google-chrome-stable")
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    chrome = chrome or (mac if mac.is_file() else None)
    if not chrome:
        raise MosError("Google Chrome is not installed")
    d = profile_dir(bid)
    d.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([str(chrome), f"--user-data-dir={d}", "--no-first-run", "--no-default-browser-check", "--new-window", url],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=clean_env())
    audit.log(ctx.db, "agent", "creative.app_login", bid, url=url)
    return {"opened": url, "next": "the owner signs in, waits about a minute, then closes that window"}


def capture(ctx, bid: str, campaign: str, script: str = "shots.json") -> dict:
    """Read-only screenshots of the app: signed in, as a visitor, or a copy running on this machine. Requests that could change data are stopped."""
    kill.check(ctx, bid)
    cfg = ctx.business_config(bid)
    d, domains, local = folder(ctx, bid, campaign), cfg["allowed_domains"], fetch.local_app(cfg)
    f = ctx.ws(bid, "assets", campaign, script)
    if f.parent != d or not f.is_file():
        raise MosError(f"{script} not found in the campaign folder")
    s = json.loads(f.read_text(encoding="utf-8"))
    at_home = bool(local) and s["base"].rstrip("/") == local
    if not at_home:
        fetch.assert_allowed(s["base"], domains)
        local = None  # a film of the live site may not wander onto this machine
    profile = profile_dir(bid)
    if s.get("signed_in", True) is False or (at_home and not profile.is_dir()):
        profile = d / "cache" / "visitor"  # never the owner's signed-in profile
    elif not profile.is_dir():
        raise MosError("no signed-in profile; run app-login and let the owner sign in, or set \"signed_in\": false for public pages")
    allow = {"always": cfg.get("capture_posts", []), "once": cfg.get("capture_posts_once", [])}
    for u in allow["always"] + allow["once"]:
        if not re.fullmatch(r"https://[a-z0-9.-]+/[\w./-]+", u) and not (local and re.fullmatch(re.escape(local) + r"/[\w./-]+", u)):
            raise MosError(f"capture exception must be one exact https URL: {u!r}")
    registry.check(ctx, "demo-video")
    demo = registry.location(ctx, ctx.config("registry.json")["skills"]["demo-video"])
    log = run([tool("node"), str(ctx.root / "mos" / "render" / "app.mjs"), str(demo), str(profile), str(f), str(d / "shots"),
               ",".join(domains), json.dumps(allow), local or ""], d, 420)
    with tx(ctx.db) as c:
        audit.log(c, "agent", "creative.capture", bid, campaign=campaign)
    return json.loads(log.strip().splitlines()[-1])


# ---------- render ----------

def render(ctx, bid: str, campaign: str) -> dict:
    kill.check(ctx, bid)
    s, d = spec(ctx, bid, campaign), folder(ctx, bid, campaign)
    out = d / "out"
    out.mkdir(exist_ok=True)
    for old in ("final.mp4", "qc.json", "package.json", "render.json"):
        (out / old).unlink(missing_ok=True)
    demo = registry.location(ctx, ctx.config("registry.json")["skills"]["demo-video"])
    registry.check(ctx, "demo-video")  # supplies the recorder and the pinned Playwright
    if s["engine"] == "demo-video":
        sc = json.loads((d / "scenes.json").read_text(encoding="utf-8"))
        domains = ctx.business_config(bid)["allowed_domains"]
        fetch.assert_allowed(sc["url"], domains)
        for scene in sc["scenes"]:
            for a in scene.get("actions", []):
                if "eval" in a:
                    raise MosError("scenes.json may not run page JavaScript")
                if "goto" in a and "//" in a["goto"]:
                    fetch.assert_allowed(a["goto"], domains)
        checked = {x.get("text", "").strip() for x in s["shots"]} | {s.get("brand", bid), *domains, ""}
        shown = [x.get("voice", "") for x in sc["scenes"]]
        shown += [x.get("card", {}).get(k) or "" for x in sc["scenes"] for k in ("title", "subtitle", "cta", "url")]
        unseen = [x for x in shown if x.strip() not in checked]
        if unseen:
            raise MosError(f"captions not covered by scene.json, so never claim-checked: {unseen}")
        py = next((p for p in (demo / ".venv/Scripts/python.exe", demo / ".venv/bin/python") if p.is_file()), None)
        if not py:
            raise MosError("demo-video has no .venv; install uv and run its dv once")
        log = run([str(py), str(demo / "scripts" / "build.py"), "build", "scenes.json", "--no-voice"], d, 1500)
        # A caption-only demo is music and clicks, which its own mixer leaves too quiet for a feed.
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(out / "demo.mp4"), "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=9",
             "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out / "final.mp4")], d, 120)
        (out / "demo.mp4").unlink()
    else:
        js = ctx.root / "mos" / "render" / "render.mjs"
        w, h = SIZES[s["aspect"]]
        n = len(s["shots"]) if s["engine"] == "carousel" else round(s["duration_sec"] * s["fps"])
        if s["engine"] == "carousel":
            shutil.copyfile(ctx.root / "mos" / "render" / "carousel.html", d / "film.html")
            (d / "data.js").write_text("window.SPEC=" + json.dumps(s).replace("<", "\\u003c") + ";\n", encoding="utf-8")
        log = run([tool("node"), str(js), str(demo), str(d), s["engine"], str(w), str(h), str(s.get("fps", 1)), str(n)], d, max(1500, n))
    (out / "render.json").write_text(json.dumps(inputs(d)), encoding="utf-8")
    with tx(ctx.db) as c:
        audit.log(c, "agent", "creative.render", bid, campaign=campaign, engine=s["engine"])
    return {"campaign": campaign, "engine": s["engine"], "log": log[-400:]}


def covers(ctx, bid: str, campaign: str) -> dict:
    """Cover images from post/covers.html. Their text goes through the same claim rules as everything else."""
    kill.check(ctx, bid)
    d = folder(ctx, bid, campaign)
    if not (d / "post" / "covers.html").is_file():
        raise MosError("write post/covers.html first: one <section class=\"still\" id=\"tiktok-cover\"> per image")
    registry.check(ctx, "demo-video")
    demo = registry.location(ctx, ctx.config("registry.json")["skills"]["demo-video"])
    text = json.loads(run([tool("node"), str(ctx.root / "mos" / "render" / "stills.mjs"), str(demo), str(d)], d, 120).strip().splitlines()[-1])
    known = {e["id"]: e["state"] for e in workspace.evidence_state(ctx, bid)}
    bad = [f"{k}: {x}" for k, t in text.items() for x in workspace.check_text(t, known)]
    if bad:
        for k in text:
            (d / "post" / f"{k}.jpg").unlink(missing_ok=True)
        raise MosError("claims: " + "; ".join(bad))
    if (d / "rights.json").is_file():  # covers.html and anything it adds, such as a logo, still need rows of their own
        r = json.loads((d / "rights.json").read_text(encoding="utf-8"))
        r["assets"].update({f"post/{k}.jpg": {"source": "rendered from post/covers.html", "license": "owner", "commercial_use": True,
                                              "attribution": "none", "ai_generated": True} for k in text})
        (d / "rights.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    audit.log(ctx.db, "agent", "creative.covers", bid, campaign=campaign)
    return text


# ---------- QC ----------

def inputs(d: Path) -> dict:
    """What a render is made from. A video that does not match these was made from something else."""
    return {p.name: sha_file(p) for p in sorted(d.iterdir()) if p.is_file() and p.name != "rights.json"}


def qc(ctx, bid: str, campaign: str) -> dict:
    s, d = spec(ctx, bid, campaign), folder(ctx, bid, campaign)
    out = d / "out"
    w, h = SIZES[s["aspect"]]
    fails, notes, files = [], [], []
    try:
        made_from = json.loads((out / "render.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        made_from = None
    if made_from != inputs(d):
        fails.append("stale: the script, film, audio or an image changed since this was rendered; render it again")
    if s["engine"] == "carousel":
        files = sorted(out.glob("slide-*.png"))
        if len(files) != len(s["shots"]):
            fails.append(f"{len(files)} slides for {len(s['shots'])} shots")
        for f in files:
            b = f.read_bytes()[:24]
            if b[:8] != b"\x89PNG\r\n\x1a\n" or (int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")) != (w, h):
                fails.append(f"{f.name} is not a {w}x{h} PNG")
    else:
        f = out / "final.mp4"
        if not f.is_file():
            raise MosError("nothing rendered yet")
        files = [f]
        j = json.loads(run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(f)], out, 60))
        v = next((x for x in j["streams"] if x["codec_type"] == "video"), {})
        a = next((x for x in j["streams"] if x["codec_type"] == "audio"), None)
        dur = float(j["format"]["duration"])
        if (v.get("width"), v.get("height")) != (w, h):
            fails.append(f"size {v.get('width')}x{v.get('height')}, expected {w}x{h}")
        if v.get("codec_name") != "h264" or v.get("pix_fmt") != "yuv420p":
            fails.append(f"codec {v.get('codec_name')}/{v.get('pix_fmt')}")
        n, m = v.get("r_frame_rate", "0/1").split("/")
        if abs(int(n) / int(m) - s["fps"]) > 0.01:
            fails.append(f"fps {n}/{m}")
        if abs(dur - s["duration_sec"]) > 0.5:
            fails.append(f"duration {dur:.2f}s, expected {s['duration_sec']}s")
        log = run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(f), "-vf", "blackdetect=d=0.4:pix_th=0.03,freezedetect=n=-60dB:d=3",
                   "-an", "-f", "null", "-"], out, 300)
        fails += [f"black from {x}s" for x in re.findall(r"black_start:([\d.]+)", log)]
        notes += [f"still for 3s or more from {x}s" for x in re.findall(r"freeze_start: ([\d.]+)", log)]
        if not a:
            fails.append("no audio track")
        else:
            if a["codec_name"] != "aac" or a["sample_rate"] != "48000":
                fails.append(f"audio {a['codec_name']} {a['sample_rate']}")
            e = run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(f), "-af", "ebur128=peak=true", "-vn", "-f", "null", "-"], out, 300)
            lufs, peak = float(re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", e)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", e)[-1])
            notes.append(f"loudness {lufs} LUFS, true peak {peak} dBFS")
            if not -20 <= lufs <= -12:
                fails.append(f"loudness {lufs} LUFS outside -20..-12")
            if peak > -0.5:
                fails.append(f"true peak {peak} dBFS")
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(f), "-vf", f"fps=16/{dur:.3f},scale={'300' if w < h else '480'}:-1,tile=4x4",
             "-frames:v", "1", "sheet.png"], out, 120)
    r = {"pass": not fails, "fails": fails, "notes": notes, "spec": sha_file(d / "scene.json"),
         "files": {ctx.rel(bid, f): sha_file(f) for f in files}, "at": iso()}
    (out / "qc.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    return r


# ---------- rights and package ----------

RIGHTS = {"source", "license", "commercial_use", "attribution", "ai_generated"}
IGNORE = {"scene.json", "scenes.json", "rights.json", "data.js"}


def rights(ctx, bid: str, campaign: str) -> list[str]:
    """Every input file, plus fonts, music and voice, needs a row that allows commercial use."""
    d = folder(ctx, bid, campaign)
    try:
        rows = json.loads((d / "rights.json").read_text(encoding="utf-8"))["assets"]
    except (OSError, KeyError, json.JSONDecodeError) as e:
        return [f"rights.json unreadable: {e}"]
    out = []
    for name, r in rows.items():
        if RIGHTS - set(r):
            out.append(f"{name}: missing {', '.join(sorted(RIGHTS - set(r)))}")
        elif r["commercial_use"] is not True:
            out.append(f"{name}: commercial use is not confirmed")
    inputs = [p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()
              and not {"out", "build", "cache"} & set(p.relative_to(d).parts[:1]) and p.name not in IGNORE]
    made = {f"post/{campaign}.mp4", "post/package.json", "post/post-kit.txt"}  # written by the kit step, from files that have rows
    out += [f"{f}: no rights entry" for f in inputs if f not in rows and f not in made]
    out += [f"{k}: no rights entry" for k in ("font:*", "voice:*", "music:*") if not any(n.startswith(k[:-1]) for n in rows)]
    return out


def passed_qc(ctx, bid: str, campaign: str) -> dict:
    d = folder(ctx, bid, campaign)
    try:
        q = json.loads((d / "out" / "qc.json").read_text(encoding="utf-8"))
    except OSError:
        raise MosError("run qc first") from None
    if not q["pass"]:
        raise MosError("QC failed: " + "; ".join(q["fails"]))
    if q["spec"] != sha_file(d / "scene.json") or any(not ctx.ws(bid, f).is_file() or sha_file(ctx.ws(bid, f)) != h for f, h in q["files"].items()):
        raise MosError("the spec or the render changed after QC; run qc again")
    return q


def package(ctx, bid: str, campaign: str, reviewed: str) -> dict:
    """Stages the exact files for the owner. `reviewed` says what a person or agent saw when they looked at the frames."""
    s, d = spec(ctx, bid, campaign), folder(ctx, bid, campaign)
    out = d / "out"
    if len(reviewed.split()) < 8:
        raise MosError("describe what you saw in the frames and heard in the audio; QC alone is not a review")
    q = passed_qc(ctx, bid, campaign)
    bad = rights(ctx, bid, campaign)
    if bad:
        raise MosError("rights: " + "; ".join(bad))
    p = {"campaign": campaign, "aspect": s["aspect"], "caption": s["caption"], "alt_text": s["alt_text"], "cta_url": s["cta_url"],
         "ai_disclosure": s.get("ai_disclosure", "none required: no generated people, scenes or endorsements"), "cost_usd": 0,
         "reviewed": reviewed, "qc_notes": q["notes"], "files": q["files"]}
    (out / "package.json").write_text(json.dumps(p, indent=1), encoding="utf-8")
    files = [*q["files"], ctx.rel(bid, d / "rights.json"), ctx.rel(bid, d / "scene.json"), ctx.rel(bid, out / "package.json")]
    with tx(ctx.db) as c:
        for f, h in q["files"].items():
            c.execute("INSERT OR REPLACE INTO assets VALUES(?,?,?,?,?,'packaged',?)", (bid, f, h, campaign, s["aspect"], iso()))
    aid = approvals.stage(ctx, bid, "asset.approve", "local", p, files)
    return {"action": aid, "files": list(q["files"])}


def mark_approved(ctx, bid: str, campaign: str, files: dict) -> str:
    with tx(ctx.db) as c:
        for f, h in files.items():
            n = c.execute("UPDATE assets SET status='approved' WHERE business_id=? AND path=? AND hash=? AND campaign=?",
                          (bid, f, h, campaign)).rowcount
            if not n:
                raise adapters.DefiniteFailure(f"{f} was packaged again since this was staged")
    return f"local:asset:{campaign}"
