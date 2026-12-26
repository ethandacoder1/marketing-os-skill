"""A week (or a month) of text posts: written in one file, checked, then packed as a copy-and-paste kit with a calendar."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import approvals, audit, claims, fetch, kill, voice
from .core import MosError, iso, sha_file
from .creative import CAMPAIGN
from .posting import URL

GOALS = {"reach", "trust", "talk", "sale"}
KEYS = {"id", "platform", "date", "time", "text", "goal", "why", "first_comment", "image", "alt_text"}
NEED = {"id", "platform", "date", "time", "text", "goal", "why"}


def folder(ctx, bid: str, campaign: str) -> Path:
    if not CAMPAIGN.fullmatch(campaign):
        raise MosError(f"invalid campaign id {campaign!r}")
    ctx.require_business(bid)
    return ctx.ws(bid, "campaigns", campaign)


def load(ctx, bid: str, campaign: str) -> list[dict]:
    f = folder(ctx, bid, campaign) / "posts.json"
    try:
        posts = json.loads(f.read_text(encoding="utf-8"))["posts"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as e:
        raise MosError(f'campaigns/{campaign}/posts.json should look like {{"posts": [...]}}: {type(e).__name__}') from None
    if not isinstance(posts, list) or not posts or not all(isinstance(p, dict) for p in posts):
        raise MosError("posts.json has no posts")
    return posts


def _start(s: str, n: int = 5) -> str:
    return " ".join(re.findall(r"\w+", s.lower())[:n])


def _key(s: str) -> str:
    return " ".join(re.findall(r"\w+", URL.sub("", s).lower()))


def problems(ctx, bid: str, campaign: str, today: dt.date | None = None) -> list[str]:
    posts, plats, cfg = load(ctx, bid, campaign), ctx.config("platforms.json")["platforms"], ctx.business_config(bid)
    k, today, out = claims.known(ctx, bid), today or dt.date.today(), []
    seen, opening, whole = set(), {}, {}
    for i, p in enumerate(posts, 1):
        name = str(p.get("id") or f"post {i}")
        gap, extra = NEED - set(p), set(p) - KEYS
        if gap or extra or not all(isinstance(p[x], str) and p[x].strip() for x in NEED & set(p)):
            out.append(f"{name}: " + (f"missing {', '.join(sorted(gap))}" if gap else f"unknown field {', '.join(sorted(extra))}" if extra else "a field is empty"))
            continue
        c = plats.get(p["platform"])
        if not c or "post_chars" not in c:
            out.append(f"{name}: {p['platform']} does not take this kind of post; choose from {', '.join(x for x, y in plats.items() if 'post_chars' in y)}")
            continue
        if name in seen:
            out.append(f"{name}: two posts have this id")
        seen.add(name)
        if p["goal"] not in GOALS:
            out.append(f"{name}: goal is one of {', '.join(sorted(GOALS))}")
        try:
            when = dt.date.fromisoformat(p["date"])
            if when < today:
                out.append(f"{name}: {p['date']} has passed")
        except ValueError:
            out.append(f"{name}: the date looks like 2027-01-05")
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", p["time"]):
            out.append(f"{name}: the time looks like 18:00")
        said = p["text"] + "\n" + p.get("first_comment", "")
        size = len(URL.sub("x" * c["url_chars"], p["text"]) if c.get("url_chars") else p["text"])
        if c.get("emoji_bytes"):
            size += sum(3 for ch in p["text"] if ord(ch) > 0xFFFF)
        if size > c["post_chars"]:
            out.append(f"{name}: {size} characters; {p['platform']} allows {c['post_chars']}")
        n = len(re.findall(r"(?<!\w)#\w+", p["text"]))
        if n > c["max_hashtags"]:
            out.append(f"{name}: {n} hashtags; use at most {c['max_hashtags']}")
        if c.get("no_phone") and re.search(r"\+?\d[\d ().-]{7,}\d", p["text"]):
            out.append(f"{name}: Google may reject a post with a phone number in it; use the Call button")
        if c.get("needs_image") and not p.get("image"):
            out.append(f"{name}: {p['platform']} needs an image")
        if p.get("image"):
            if not ctx.ws(bid, p["image"]).is_file():
                out.append(f"{name}: image not found: {p['image']}")
            if not p.get("alt_text", "").strip():
                out.append(f"{name}: the image needs alt text")
        if re.search(r"\bTODO\b|\{\{|\bXXX\b|\[(?:name|link|your [^\]]+)\]", said, re.I):
            out.append(f"{name}: a placeholder was left in the text")
        out += [f"{name}: {x}" for x in claims.check_text(said, k, public=True) + claims.check_text(p.get("alt_text", ""), k, public=True) + voice.problems(ctx, bid, said)]
        for u in URL.findall(said):
            q = parse_qs(urlsplit(u).query)
            try:
                if fetch.assert_link(u, cfg) and (q.get("utm_source") != [p["platform"]] or not q.get("utm_medium") or q.get("utm_campaign") != [campaign]):
                    out.append(f"{name}: link needs utm_source={p['platform']}, utm_medium and utm_campaign={campaign}")
            except MosError:
                out.append(f"{name}: link leaves the business's own site: {urlsplit(u).hostname}")
        first = _start(p["text"])
        if first in opening and opening[first][1] == p["platform"]:
            out.append(f"{name}: opens like {opening[first][0]}; give each post its own first line")
        opening.setdefault(first, (name, p["platform"]))
        if _key(p["text"]) in whole:
            out.append(f"{name}: the same words as {whole[_key(p['text'])]}; write it for {p['platform']}")
        whole.setdefault(_key(p["text"]), name)
    sales = sum(p.get("goal") == "sale" for p in posts)
    if len(posts) >= 4 and sales * 2 > len(posts):
        out.append(f"{sales} of {len(posts)} posts ask for a sale; keep it to half or fewer")
    return list(dict.fromkeys(out))


def _ics(s: str) -> str:
    s = s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    out, line = [], ""
    for ch in s:  # lines hold 75 bytes at most
        if len((line + ch).encode()) > 60:
            out.append(line)
            line = ""
        line += ch
    return "\r\n ".join(out + [line])


def build(ctx, bid: str, campaign: str) -> dict:
    """posts.txt to copy from, and calendar.ics to drop into any calendar."""
    kill.check(ctx, bid)
    bad = problems(ctx, bid, campaign)
    if bad:
        raise MosError("posts: " + "; ".join(bad))
    posts = sorted(load(ctx, bid, campaign), key=lambda p: (p["date"], p["time"]))
    plats, d = ctx.config("platforms.json")["platforms"], folder(ctx, bid, campaign) / "kit"
    d.mkdir(exist_ok=True)
    bar, txt, ics = "=" * 48, [f"POSTS: {campaign}", "Times are your customers' time. Copy each post as it is.", ""], ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//marketing-os//posts//EN"]
    for p in posts:
        t = dt.datetime.fromisoformat(f"{p['date']}T{p['time']}")
        txt += ["", bar, f"{t:%A} {t.day} {t:%B}, {p['time']}: {plats[p['platform']]['section']}", bar, "", p["text"].strip(), ""]
        if p.get("first_comment"):
            txt.append(f"--- FIRST COMMENT ---\n{p['first_comment'].strip()}\n")
        if p.get("image"):
            txt.append(f"--- IMAGE ---\n{p['image']}\nAlt text: {p['alt_text']}\n")
        txt += [f"--- WHY THIS ONE ---\n{p['why'].strip()}\n"]
        ics += ["BEGIN:VEVENT", f"UID:{campaign}-{p['id']}@marketing-os", f"DTSTAMP:{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}", f"DTSTART:{t:%Y%m%dT%H%M%S}", "DURATION:PT15M",
                "SUMMARY:" + _ics(f"Post on {p['platform']}: {p['text'].strip().splitlines()[0][:60]}"), "DESCRIPTION:" + _ics(p["text"].strip()), "END:VEVENT"]
    (d / "posts.txt").write_text("\n".join(txt), encoding="utf-8", newline="\n")
    (d / "calendar.ics").write_text("\r\n".join(ics + ["END:VCALENDAR", ""]), encoding="utf-8", newline="")
    m = {"campaign": campaign, "status": "manual_required", "made": iso(), "files": {x: sha_file(d / x) for x in ("posts.txt", "calendar.ics")}}
    (d / "package.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    audit.log(ctx.db, "agent", "posts.kit", bid, campaign=campaign, posts=len(posts))
    return {"folder": ctx.rel(bid, d), "posts": len(posts), "files": list(m["files"]), "status": "manual_required"}


def stage_drafts(ctx, bid: str, campaign: str, channels: dict[str, str]) -> list[dict]:
    """One approval per post. After the owner signs, each can be handed to Buffer as a draft and nothing more."""
    bad = problems(ctx, bid, campaign)
    if bad:
        raise MosError("posts: " + "; ".join(bad))
    posts = [p for p in load(ctx, bid, campaign) if p["platform"] in channels]
    if not posts:
        raise MosError(f"no posts for {', '.join(channels) or 'any channel'}")
    pictures = [p["id"] for p in posts if p.get("image")]
    if pictures:
        raise MosError(f"{', '.join(pictures)}: posts with an image go up by hand, from the kit")
    return [{"post": p["id"], **({"first_comment_by_hand": p["first_comment"].strip()} if p.get("first_comment") else {}), "action": approvals.stage(ctx, bid, "buffer.draft", channels[p["platform"]], {"text": p["text"].strip(), "platform": p["platform"], "campaign": campaign})} for p in posts]
