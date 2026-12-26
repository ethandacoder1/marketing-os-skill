"""Manual posting packages, post results, and product drift. Local files only: the owner uploads by hand."""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import approvals, audit, claims, creative, fetch, kill, voice, workspace
from .core import MosError, iso, now, parse_time, sha_file
from .db import tx

URL = re.compile(r"https?://[^\s<>\"')]+")
DATE = re.compile(r"\b(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,? (\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December)\b")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
DAYS = ["Mon", "Tues", "Wednes", "Thurs", "Fri", "Satur", "Sun"]
METRICS = {"views", "reach", "likes", "comments", "shares", "saves", "link_clicks", "signups", "followers", "avg_watch_sec", "full_watch_pct"}
MIN_VIEWS, MIN_POSTS = 500, 3


# ---------- product drift ----------

def product(ctx, bid: str) -> dict | None:
    f = ctx.ws(bid, "product.toml")
    ctx.require_business(bid)
    if not f.is_file():
        return None
    try:
        return tomllib.loads(f.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise MosError(f"product.toml unreadable: {e}") from None


def _git(repo: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", timeout=60,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise MosError(f"cannot read the product repo: {e}") from None
    if r.returncode:
        raise MosError(f"cannot read the product repo: {r.stderr.strip()[-200:]}")
    return r.stdout


def drift(ctx, bid: str) -> dict:
    """Which facts and finished assets were made from product code that has since changed. Reads git; changes nothing."""
    p = product(ctx, bid)
    if not p or not p.get("repo"):
        return {"watching": False, "note": "no product code listed in product.toml; finished assets are not checked against the product"}
    repo, ref, watch = Path(p["repo"]).expanduser(), p["ref"], p["watch"]
    if ref.startswith("-") or any(w.startswith("-") for w in watch):
        raise MosError("product.toml: bad ref or path")
    head = _git(repo, "log", "-1", "--format=%h %cI", ref).split()
    made = {"facts": p["facts_ref"]}
    for f in sorted(ctx.ws(bid, "assets").glob("*/scene.json")):
        try:
            at = json.loads(f.read_text(encoding="utf-8")).get("product_ref")
        except json.JSONDecodeError:
            continue
        if at:
            made[f.parent.name] = at
    changed = {}
    for name, at in made.items():
        if not re.fullmatch(r"[0-9a-f]{7,40}", at):
            raise MosError(f"{name}: product_ref must be a commit id")
        files = _git(repo, "diff", "--name-only", at, ref, "--", *watch).split("\n")
        if any(files):
            changed[name] = [x for x in files if x]
    return {"watching": True, "product_commit": head[0], "committed": head[1], "checked": sorted(made), "changed": changed}


# ---------- post kit ----------

def parse_kit(text: str) -> dict[str, dict[str, str]]:
    """{SECTION: {FIELD: text}}. Fields start with `--- NAME ---` or a line in capitals."""
    out = {}
    for name, body in re.findall(r"^=+\n([^\n=]+)\n=+\n(.*?)(?=^=+\n[^\n=]+\n=+\n|\Z)", text.lstrip("\ufeff").replace("\r\n", "\n"), re.M | re.S):
        fields, cur = {}, ""
        for line in body.split("\n"):
            m = re.fullmatch(r"--- (.+?) ---|([A-Z][A-Z ]{4,})", line.strip())
            if m:
                cur = (m[1] or m[2]).strip()
                fields[cur] = ""
            elif cur:
                fields[cur] += line + "\n"
        out[name.strip()] = {k: v.strip() for k, v in fields.items()}
    return out


def _prices(ctx, bid: str) -> tuple[set, dict, list]:
    p = product(ctx, bid) or {}
    return {f"{float(x):.2f}" for x in p.get("prices", [])}, p.get("paid_features", {}), p.get("no_signup_paths", [])


def platforms(ctx, bid: str) -> dict:
    """The places this project posts to: `platforms` in business.toml, or the three short-video apps."""
    every, want = ctx.config("platforms.json")["platforms"], ctx.business_config(bid).get("platforms") or ["tiktok", "instagram", "youtube"]
    bad = [p for p in want if p not in every]
    if bad:
        raise MosError(f"unknown platform {', '.join(bad)}; choose from {', '.join(every)}")
    return {p: every[p] for p in want}


def kit_problems(ctx, bid: str, campaign: str, today: dt.date | None = None) -> list[str]:
    s, d = creative.spec(ctx, bid, campaign), creative.folder(ctx, bid, campaign) / "post"
    f = d / "post-kit.txt"
    if not f.is_file():
        raise MosError(f"write {ctx.rel(bid, d)}/post-kit.txt first")
    text, plats = f.read_text(encoding="utf-8"), platforms(ctx, bid)
    kit, out, today = parse_kit(text), [], today or dt.date.today()
    cfg = ctx.business_config(bid)
    has_link = bool(cfg["allowed_domains"] or cfg.get("link_domains"))
    prices, paid, open_paths = _prices(ctx, bid)
    out += claims.check_text(text, claims.known(ctx, bid), public=True) + voice.problems(ctx, bid, text)
    if re.search(r"\bTODO\b|\{\{|\bXXX\b", text):
        out.append("a placeholder was left in the text")
    out += [f"price ${x} is not a current price" for x in re.findall(r"\$(\d+(?:\.\d+)?)", text) if prices and f"{float(x):.2f}" not in prices]
    for day, num, month in DATE.findall(text):
        for year in (today.year, today.year + 1):
            try:
                when = dt.date(year, MONTHS.index(month) + 1, int(num))
            except ValueError:
                when = None
                break
            if when >= today:
                break
        if not when or DAYS[when.weekday()] != day:
            out.append(f"{day}day {num} {month} is not a real upcoming date")
    campaigns = set()
    for key, c in plats.items():
        sec = kit.get(c["section"])
        if not sec:
            out.append(f"missing section {c['section']}")
            continue
        out += [f"{key}: missing {x}" for x in c["fields"] if not sec.get(x)]
        for field, limit in c["max_chars"].items():
            size = len(URL.sub("x" * c["url_chars"], sec.get(field, "")) if c.get("url_chars") else sec.get(field, ""))
            if size > limit:
                out.append(f"{key}: {field} is {size} characters; the limit is {limit}")
        for field in ("CAPTION", "DESCRIPTION"):
            n = len(re.findall(r"(?<!\w)#\w+", sec.get(field, "")))
            if n > c["max_hashtags"]:
                out.append(f"{key}: {n} hashtags; use at most {c['max_hashtags']}")
        if s.get("audio") and c.get("ai_voice_label") and not re.search(r"AI label: On\b", sec.get("SETTINGS", "")):
            out.append(f"{key}: the video has an AI voice, so its settings must say 'AI label: On'")
        cover = d / f"{key}-cover.jpg"
        if not c["cover"]:
            pass
        elif not cover.is_file():
            out.append(f"{key}: {cover.name} is missing")
        else:
            size = creative.run([creative.tool("ffprobe"), "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(cover)], d, 30).strip()
            if size != c["cover"]:
                out.append(f"{key}: cover is {size}, not {c['cover']}")
        whole = "\n".join(sec.values())
        hits = [k for k in paid if k.lower() in whole.lower()]
        if hits and not re.search(r"\bpaid\b", whole, re.I):
            out.append(f"{key}: names {', '.join(hits)} without saying some features are paid")
        links = URL.findall(whole)
        if not links and has_link:
            out.append(f"{key}: no trackable link")
        for u in links:
            x, q = urlsplit(u), parse_qs(urlsplit(u).query)
            try:
                own = fetch.assert_link(u, cfg)
            except MosError:
                out.append(f"{key}: link leaves the business's own site: {x.hostname}")
                continue
            if not own:
                continue  # an app store or booking page has no use for these tags
            if q.get("utm_source") != [key] or not q.get("utm_medium") or not q.get("utm_campaign"):
                out.append(f"{key}: link needs utm_source={key}, utm_medium and utm_campaign")
            campaigns.update(q.get("utm_campaign", []))
            if open_paths and x.path not in open_paths:
                out.append(f"{key}: {x.path} needs a signup, which fails inside in-app browsers")
    for name, sec in kit.items():  # extra sections, such as a second video with a campaign name of its own
        if name not in {c["section"] for c in plats.values()}:
            for u in URL.findall("\n".join(sec.values())):
                q = parse_qs(urlsplit(u).query)
                try:
                    good = not fetch.assert_link(u, cfg) or all(q.get(k) for k in ("utm_source", "utm_medium", "utm_campaign"))
                except MosError:
                    good = False
                if not good:
                    out.append(f"{name}: link must stay on the business's own site and carry all three utm tags")
    if len(campaigns) > 1:
        out.append(f"links use more than one utm_campaign: {', '.join(sorted(campaigns))}")
    for other in ctx.ws(bid, "assets").glob("*/post/post-kit.txt"):
        if other.parent.parent.name != campaign and campaigns & {c for u in URL.findall(other.read_text(encoding="utf-8")) for c in parse_qs(urlsplit(u).query).get("utm_campaign", [])}:
            out.append(f"utm_campaign is already used by {other.parent.parent.name}; give this video its own")
    for name in ("AFTER YOU POST",):
        if name not in kit:
            out.append(f"missing section {name}")
    out += [f"missing {x}" for x in ("READY REPLIES", "OTHER OPENING LINES TO TEST") if not kit.get("AFTER YOU POST", {}).get(x)]
    return list(dict.fromkeys(out))


def kit(ctx, bid: str, campaign: str) -> dict:
    """The manual posting package: checked kit, covers and the exact video that passed QC, in one folder."""
    kill.check(ctx, bid)
    problems = kit_problems(ctx, bid, campaign)
    if campaign in drift(ctx, bid).get("changed", {}):
        problems.append("the product changed since this was filmed; run drift, then refilm or confirm and update product_ref")
    if problems:
        raise MosError("kit: " + "; ".join(problems))
    d = creative.folder(ctx, bid, campaign)
    files = creative.passed_qc(ctx, bid, campaign)["files"]
    for old in (d / "post").glob("*.mp4"):
        old.unlink()
    for f in files:
        shutil.copyfile(ctx.ws(bid, f), d / "post" / f"{campaign}{Path(f).suffix}")
    m = {"campaign": campaign, "status": "manual_required", "made": iso(),
         "files": {x.name: sha_file(x) for x in sorted((d / "post").iterdir()) if x.name != "package.json"}}
    (d / "post" / "package.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    audit.log(ctx.db, "agent", "posting.kit", bid, campaign=campaign)
    return {"folder": ctx.rel(bid, d / "post"), "files": list(m["files"]), "status": "manual_required"}


# ---------- what was posted, and how it did ----------

def posted(ctx, bid: str, campaign: str, platform: str, url: str, hook: str, at: str | None = None) -> dict:
    ctx.require_business(bid)
    plats = ctx.config("platforms.json")["platforms"]
    if platform not in plats:
        raise MosError(f"platform must be one of {', '.join(plats)}")
    u = urlsplit(url)
    if u.scheme != "https" or (u.hostname or "").removeprefix("www.").removeprefix("m.") not in plats[platform]["hosts"]:
        raise MosError(f"that is not a {platform} link")
    if not creative.folder(ctx, bid, campaign).is_dir() and not ctx.ws(bid, "campaigns", campaign, "posts.json").is_file():
        raise MosError(f"no campaign {campaign}")
    when = parse_time(at) if at else now()
    if when > now() + dt.timedelta(minutes=5):
        raise MosError("posted time is in the future")
    clean = f"https://{u.hostname}{u.path}" + (f"?v={parse_qs(u.query)['v'][0]}" if "v" in parse_qs(u.query) else "")
    with tx(ctx.db) as c:
        if c.execute("SELECT 1 FROM posts WHERE business_id=? AND url=?", (bid, clean)).fetchone():
            raise MosError("that post is already logged")
        c.execute("INSERT INTO posts VALUES(?,?,?,?,?,?)", (bid, campaign, platform, clean, hook.strip(), iso(when)))
        audit.log(c, "operator", "posting.posted", bid, campaign=campaign, platform=platform, url=clean)
    return {"post": clean}


def result(ctx, bid: str, url: str, metrics: dict, at: str | None = None) -> dict:
    bad = set(metrics) - METRICS
    if bad or not metrics:
        raise MosError(f"metrics are: {', '.join(sorted(METRICS))}")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 for v in metrics.values()):
        raise MosError("each metric is a number, zero or more; leave out what the platform does not show")
    r = ctx.db.execute("SELECT * FROM posts WHERE business_id=? AND url=?", (bid, url.split("&")[0])).fetchone()
    if not r:
        raise MosError("log the post first with `posted`")
    when = parse_time(at) if at else now()
    if not parse_time(r["posted_at"]) <= when <= now() + dt.timedelta(minutes=5):
        raise MosError("the reading must be between the time it was posted and now")
    with tx(ctx.db) as c:
        c.execute("INSERT OR REPLACE INTO post_results VALUES(?,?,?,?)", (bid, r["url"], iso(when), json.dumps(metrics, sort_keys=True)))
        audit.log(c, "operator", "posting.result", bid, url=r["url"])
    return {"post": r["url"], "recorded": metrics}


def winner(rows: list[dict]) -> dict:
    """Which opening earned more than chance would explain, by the most useful number every post has. One in twenty would still be luck."""
    for k in ("signups", "link_clicks", "shares", "saves", "comments"):
        if not all(k in x["counts"] for x in rows):
            continue
        best = max(rows, key=lambda x: x["counts"][k] / x["views"])
        rest = [x for x in rows if x is not best]
        n, usual = best["counts"][k], best["views"] * sum(x["counts"][k] for x in rest) / sum(x["views"] for x in rest)
        if n >= 10 and (n - usual) / (n + usual) ** 0.5 >= 2:
            return {"keep": best["hook"], "because": f"{n} {k.replace('_', ' ')}, where the other posts' rate would give about {round(usual)}",
                    "test_next": "the same kind of opening on a new topic; change nothing else"}
    return {"keep": None, "because": "no opening is clearly ahead of the others yet", "test_next": "one opening of a kind not tried yet, on a topic already used"}


def learn(ctx, bid: str) -> dict:
    """Latest reading per post, compared only within one platform and only once there is enough to compare."""
    ctx.require_business(bid)
    out = {}
    for r in ctx.db.execute("SELECT * FROM posts WHERE business_id=? ORDER BY posted_at", (bid,)).fetchall():
        x = ctx.db.execute("SELECT * FROM post_results WHERE business_id=? AND url=? ORDER BY observed_at DESC LIMIT 1", (bid, r["url"])).fetchone()
        m = json.loads(x["metrics"]) if x else {}
        v = m.get("views", 0)
        per = {k: round(1000 * m[k] / v, 1) for k in ("likes", "comments", "shares", "saves", "link_clicks", "signups") if v and k in m}
        age = round((parse_time(x["observed_at"]) - parse_time(r["posted_at"])).total_seconds() / 3600) if x else None
        out.setdefault(r["platform"], []).append({"url": r["url"], "campaign": r["campaign"], "hook": r["hook"], "views": m.get("views"),
                                                  "hours_after_posting": age, "per_1000_views": per, "counts": m,
                                                  **{k: m[k] for k in ("avg_watch_sec", "full_watch_pct") if k in m}})
    report = {}
    for p, rows in out.items():
        enough = [x for x in rows if (x["views"] or 0) >= MIN_VIEWS]
        verdict = "compare hooks by shares, saves and watch time; treat a winner as a hypothesis to repeat" if len(enough) >= MIN_POSTS else \
            f"insufficient data: {len(enough)} of {MIN_POSTS} posts have {MIN_VIEWS} or more views"
        report[p] = {"verdict": verdict, **(winner(enough) if len(enough) >= MIN_POSTS else {}), "posts": sorted(rows, key=lambda x: -(x["per_1000_views"].get("shares", 0)))}
    return report or {"verdict": "insufficient data: no posts logged"}
