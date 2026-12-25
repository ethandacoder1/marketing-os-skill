"""Audit of the owner's own public site: crawl politely, open key pages as a phone would, list problems with a fix, and compare with last time.

Reads only. It scores nothing: there is no honest single number for "SEO"."""
from __future__ import annotations

import json
import re
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from . import audit, creative, fetch, kill, measure, registry, workspace
from .core import MosError, iso, now

MAX_PAGES, MAX_LIMIT, VISITS, SLOW_MS = 60, 300, 6, 2500
SEV = {"high": 0, "medium": 1, "low": 2}
FIX = {
    "broken": ("high", "Page returns an error", "Restore it, redirect it to the closest page, or remove the links to it"),
    "unreachable": ("medium", "Page did not answer", "Load it by hand; if it is slow or down, fix the server"),
    "sitemap_error": ("high", "Listed in the sitemap but returns an error or redirects", "List only final addresses that load"),
    "noindex_in_sitemap": ("high", "In the sitemap but tells search engines not to index it", "Remove one or the other"),
    "empty_without_js": ("high", "Almost no text until scripts run", "Render the main text on the server or at build time"),
    "no_title": ("high", "No title", "Write a unique title that says what the page is"),
    "same_title": ("medium", "Several pages share one title", "Give each page its own title"),
    "no_description": ("medium", "No description", "Write one or two sentences a searcher would click"),
    "same_description": ("low", "Several pages share one description", "Write one per page"),
    "long_title": ("low", "Title over 65 characters, so it may be cut off", "Put the important words first"),
    "no_h1": ("medium", "No main heading", "Add one H1 that matches what the page is about"),
    "no_canonical": ("low", "No canonical address", "Add a canonical link to the page's own address"),
    "canonical_elsewhere": ("medium", "Canonical points to a different page", "Check it is deliberate; otherwise point it to itself"),
    "no_alt": ("low", "Images without alternative text", "Describe the image, or use alt=\"\" for decoration"),
    "bad_schema": ("medium", "Structured data is not valid JSON", "Fix the JSON-LD"),
    "no_viewport": ("medium", "No mobile viewport setting", "Add the viewport meta tag"),
    "orphan": ("low", "In the sitemap, but no link to it was found", "Check that a visitor can reach it; if not, link to it from a related page. Links that appear only after scrolling or searching are not seen here"),
    "no_sitemap": ("medium", "No readable sitemap", "Publish one and name it in robots.txt"),
    "slow": ("medium", "Main content took over 2.5 s on a simulated phone", "Look at the named element first: size, format, and what blocks it"),
    "shifts": ("medium", "The layout jumps while loading", "Reserve space for images, fonts and banners"),
    "script_error": ("medium", "Script error while loading", "Fix the error shown"),
    "sideways": ("medium", "The page scrolls sideways on a phone", "Find the element wider than the screen"),
    "unnamed": ("medium", "Links or buttons with no name for screen readers", "Add text or an aria-label"),
}


class Head(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.d = {"canonical": "", "robots": "", "viewport": False, "h1": 0, "no_alt": 0, "schema": [], "bad_schema": 0}
        self._ld = None

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.d["canonical"] = a.get("href", "")
        elif tag == "meta" and a.get("name", "").lower() in ("robots", "googlebot"):
            self.d["robots"] += " " + a.get("content", "").lower()
        elif tag == "meta" and a.get("name", "").lower() == "viewport":
            self.d["viewport"] = True
        elif tag == "h1":
            self.d["h1"] += 1
        elif tag == "img" and "alt" not in a:
            self.d["no_alt"] += 1
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._ld = ""

    def handle_data(self, data):
        if self._ld is not None:
            self._ld += data

    def handle_endtag(self, tag):
        if tag == "script" and self._ld is not None:
            try:
                x = json.loads(self._ld)
                self.d["schema"] += [str(y.get("@type")) for y in (x if isinstance(x, list) else x.get("@graph", [x])) if isinstance(y, dict)]
            except (ValueError, AttributeError):
                self.d["bad_schema"] += 1
            self._ld = None


def _key(u: str) -> str:
    x = urlsplit(u)
    return f"{(x.hostname or '').removeprefix('www.')}{x.path.rstrip('/') or '/'}" + (f"?{x.query}" if x.query else "")


def spread(urls: list[str]) -> list[str]:
    """One from each section in turn, so a partial look still covers the whole site instead of its first folder."""
    groups: dict[str, list] = {}
    for u in urls:
        groups.setdefault(urlsplit(u).path.strip("/").split("/")[0], []).append(u)
    rows = list(groups.values())
    return [g[i] for i in range(max(map(len, rows), default=0)) for g in rows if i < len(g)]


def _sitemap(get, start: str, listed: list[str], cap: int) -> list[str]:
    todo, out, tries = (listed or [urljoin(start, "/sitemap.xml")])[:5], [], 0
    while todo and tries < 12 and len(out) < cap:
        tries += 1
        try:
            status, _, _, body = get(todo.pop(0))
            if status != 200 or b"\0" in body or b"<!ENTITY" in body.upper():  # no entity tricks, in any encoding
                continue
            root = ET.fromstring(body)
        except (MosError, ET.ParseError):
            continue
        locs = [(e.text or "").strip() for e in root.iter() if e.tag.rsplit("}", 1)[-1] == "loc" and "image" not in e.tag]
        (todo if root.tag.endswith("sitemapindex") else out).extend(locs)
    return out[:cap]


def crawl(start: str, domains: list[str], policy: dict, limit: int, fetcher=fetch.get, sleep=time.sleep) -> dict:
    get = lambda u: fetcher(fetch.assert_allowed(u, domains), domains, policy)
    robots = urllib.robotparser.RobotFileParser()
    status, _, _, body = get(urljoin(start, "/robots.txt"))
    if status >= 500 or status in (401, 403):
        raise MosError(f"robots.txt returned {status}; treated as do not crawl")
    robots.parse(body.decode("utf-8", "replace").splitlines() if status == 200 else [])
    listed = _sitemap(get, start, robots.site_maps() or [], 5000)
    ours = []
    for u in listed:
        try:
            ours.append(fetch.assert_allowed(u, domains))
        except (MosError, ValueError):
            pass
    delay = max(policy["delay_sec"], float(robots.crawl_delay(fetch.UA) or 0))
    if delay > 20:
        raise MosError(f"robots.txt asks for {delay:.0f} s between pages; too slow for this audit")
    queue, seen, pages, linked, skipped = [start, *spread(ours)], set(), [], {}, 0
    while queue and len(pages) < limit:
        u = queue.pop(0)
        if _key(u) in seen:
            continue
        seen.add(_key(u))
        if not robots.can_fetch(fetch.UA, u):
            skipped += 1
            continue
        sleep(delay)
        p = {"url": u, "in_sitemap": u in ours}
        pages.append(p)
        try:
            p["status"], p["final"], ctype, body = get(u)
        except MosError as e:
            p.update(status=0, final=u, error=str(e)[:160])
            continue
        p["redirected"] = _key(p["final"]) != _key(u)
        seen.add(_key(p["final"]))
        if p["status"] != 200 or "html" not in ctype:
            continue
        facts, links = fetch.parse(body)
        h = Head()
        h.feed(body.decode("utf-8", "replace"))
        p.update(html=True, title=facts["title"], description=facts["description"], text_chars=facts["text_chars"], kb=round(len(body) / 1024), **h.d)
        for href in links:
            try:
                v = fetch.assert_allowed(urljoin(p["final"], href), domains)
            except (MosError, ValueError):
                continue
            if _key(v) != _key(p["final"]):
                linked.setdefault(_key(v), []).append(p["url"])
            if not urlsplit(v).query and not re.search(r"\.(png|jpe?g|webp|svg|gif|pdf|zip|mp4|xml|ico)$", urlsplit(v).path, re.I):
                queue.append(v)
    return {"start": start, "at": iso(), "sitemap_urls": len(ours), "robots_skipped": skipped, "complete": not any(_key(u) not in seen for u in queue),
            "pages": pages, "linked": {k: v[:5] for k, v in linked.items()}, "link_counts": {k: len(set(v)) for k, v in linked.items()}}


def visit(ctx, bid: str, urls: list[str]) -> list[dict]:
    registry.check(ctx, "demo-video")  # supplies the pinned Playwright
    demo = registry.location(ctx, ctx.config("registry.json")["skills"]["demo-video"])
    log = creative.run([creative.tool("node"), str(ctx.root / "mos" / "render" / "visit.mjs"), str(demo), ",".join(ctx.business_config(bid)["allowed_domains"]), *urls],
                       ctx.root, 90 * len(urls) + 60)
    return [json.loads(x) for x in log.splitlines() if x.startswith("{")]


def findings(c: dict, visits: list[dict]) -> list[dict]:
    hit: dict[str, dict] = {}

    def add(code, url, detail=""):
        hit.setdefault(code, {})[url] = detail
    linked = set(c["linked"]) | {_key(h) for v in visits for h in v.get("links", []) if _key(h) != _key(v["url"])}  # some links exist only once scripts have run
    good = [p for p in c["pages"] if p.get("html") and not p["redirected"]]
    index = [p for p in good if "noindex" not in p["robots"]]
    for p in c["pages"]:
        by = c["linked"].get(_key(p["url"]), [])
        if p["status"] == 0:
            add("unreachable", p["url"], p["error"])
        elif p["status"] >= 400:
            add("broken", p["url"], f"{p['status']}" + (f", linked from {by[0]}" if by else ""))
        if p["in_sitemap"] and (p["status"] >= 400 or p.get("redirected")):
            add("sitemap_error", p["url"], f"goes to {p['final']}" if p.get("redirected") else str(p["status"]))
    for p in good:
        if p["in_sitemap"] and "noindex" in p["robots"]:
            add("noindex_in_sitemap", p["url"])
        if p["no_alt"]:
            add("no_alt", p["url"], f"{p['no_alt']} images")
        if p["bad_schema"]:
            add("bad_schema", p["url"])
        if not p["viewport"]:
            add("no_viewport", p["url"])
    for p in index:
        u = p["url"]
        if p["text_chars"] < 200:
            add("empty_without_js", u, f"{p['text_chars']} characters")
        if not p["title"]:
            add("no_title", u)
        elif len(p["title"]) > 65:
            add("long_title", u, f"{len(p['title'])} characters")
        if not p["description"]:
            add("no_description", u)
        if not p["h1"] and p["text_chars"] >= 200:
            add("no_h1", u)
        if not p["canonical"]:
            add("no_canonical", u)
        elif _key(urljoin(u, p["canonical"])) != _key(u):
            add("canonical_elsewhere", u, p["canonical"][:120])
        if c["complete"] and p["in_sitemap"] and _key(u) not in linked and _key(u) != _key(c["start"]):
            add("orphan", u)
    for code, field in (("same_title", "title"), ("same_description", "description")):
        groups: dict[str, list] = {}
        for p in index:
            if p[field] and _key(urljoin(p["url"], p["canonical"] or p["url"])) == _key(p["url"]):
                groups.setdefault(p[field], []).append(p["url"])
        for text, us in groups.items():
            if len(us) > 1:
                for u in us:
                    add(code, u, f"{len(us)} pages: {text[:70]}")
    if not c["sitemap_urls"]:
        add("no_sitemap", c["start"])
    for v in visits:
        u = v["url"]
        if v.get("error"):
            add("unreachable", u, v["error"])
            continue
        if (v["lcp_ms"] or 0) > SLOW_MS:
            add("slow", u, f"{v['lcp_ms'] / 1000:.1f} s, {v['lcp_element'].strip()[:60]}")
        if v["cls"] > 0.1:
            add("shifts", u, f"{v['cls']} (good is 0.1 or less)")
        if v["errors"]:
            add("script_error", u, v["errors"][0])
        if v["sideways_scroll"]:
            add("sideways", u)
        if v["unnamed_controls"]:
            add("unnamed", u, f"{v['unnamed_controls']} controls")
    out = [{"code": k, "severity": FIX[k][0], "problem": FIX[k][1], "fix": FIX[k][2], "pages": len(us),
            "examples": [{"url": u, "detail": d} for u, d in list(us.items())[:5]], "urls": sorted(us)} for k, us in hit.items()]
    return sorted(out, key=lambda x: (SEV[x["severity"]], -x["pages"]))


def run(ctx, bid: str, limit: int = MAX_PAGES, browser: bool = True, fetcher=fetch.get, sleep=time.sleep, visitor=visit) -> dict:
    kill.check(ctx, bid)
    cfg = ctx.business_config(bid)
    if not cfg["website"]:
        raise MosError(f"{bid} has no website to audit")
    if not cfg["modules"].get("seo"):
        raise MosError(f"seo is off for {bid}; if the owner asked for this, run: module {bid} seo on")
    if not 1 <= limit <= MAX_LIMIT:
        raise MosError(f"between 1 and {MAX_LIMIT} pages")
    c = crawl(cfg["website"], cfg["allowed_domains"], ctx.policy["fetch"], limit, fetcher, sleep)
    good = [p for p in c["pages"] if p.get("html") and not p["redirected"]]
    if not good:
        raise MosError(f"no page could be read: {c['pages'][0].get('error') or c['pages'][0]['status']}" if c["pages"] else "robots.txt allows no page to be read")
    visits, gap = [], None
    if browser:
        ranked = [p["url"] for p in sorted(good, key=lambda p: (_key(p["url"]) != _key(c["start"]), -c["link_counts"].get(_key(p["url"]), 0)))]
        try:
            visits = visitor(ctx, bid, spread(ranked)[:VISITS])
            again = [v["url"] for v in visits if (v.get("lcp_ms") or 0) > SLOW_MS]
            if again:  # one slow load can be this computer's fault, so a slow page gets the middle of three
                more = [v for v in visitor(ctx, bid, again * 2) if v.get("lcp_ms")]
                for v in visits:
                    if v["url"] in again:
                        v["lcp_runs"] = sorted([v["lcp_ms"], *(m["lcp_ms"] for m in more if m["url"] == v["url"])])
                        v["lcp_ms"] = v["lcp_runs"][len(v["lcp_runs"]) // 2] if len(v["lcp_runs"]) > 2 else v["lcp_runs"][0]
        except MosError as e:
            gap = f"pages were not opened in a browser: {e}"
    before = ctx.db.execute("SELECT id,path,observed_at FROM evidence WHERE business_id=? AND source='mos seo crawl' ORDER BY observed_at DESC,rowid DESC LIMIT 1", (bid,)).fetchone()
    found = findings(c, visits)
    raw = {"crawl": c, "visits": visits, "findings": found}
    eid = workspace.add_evidence(ctx, bid, "export", "mos seo crawl", json.dumps(raw, indent=1).encode(), "json", quality="observed",
                                 prop=cfg["allowed_domains"][0], filters=f"up to {limit} public pages; {len(visits)} opened as a phone")
    diff = None
    if before:
        f = ctx.ws(bid, before["path"])
        if {e["id"]: e["state"] for e in workspace.evidence_state(ctx, bid)}.get(before["id"]) != "tampered":
            old = json.loads(f.read_text(encoding="utf-8"))
            was = {(x["code"], u) for x in old["findings"] for u in x["urls"]}
            cur = {(x["code"], u) for x in found for u in x["urls"]}
            looked = {p["url"] for p in c["pages"]}
            seen_before = {p["url"] for p in old["crawl"]["pages"]}
            opened = {v["url"] for v in visits}
            by_browser = {"slow", "shifts", "script_error", "sideways", "unnamed"}
            diff = {"since": before["observed_at"][:10], "new": sorted(f"{FIX[k][1]}: {u}" for k, u in cur - was if u in seen_before),
                    "fixed": sorted(f"{FIX[k][1]}: {u}" for k, u in was - cur if u in (opened if k in by_browser else looked))}
    out = ctx.ws(bid, "reports", f"seo-{now():%Y-%m-%d}.md")
    out.write_text(_markdown(bid, c, visits, found, diff, gap, eid, measure.lines(ctx, bid)), encoding="utf-8", newline="\n")
    audit.log(ctx.db, "agent", "seo.audit", bid, evidence=eid, pages=len(c["pages"]))
    return {"report": ctx.rel(bid, out), "evidence": eid, "pages_read": len(c["pages"]), "whole_site": c["complete"], "opened_as_a_phone": len(visits), "gap": gap,
            "findings": [{k: x[k] for k in ("severity", "problem", "pages", "fix")} | {"example": x["examples"][0]} for x in found], "since_last_time": diff}


def seconds(ms) -> str:
    return f"{ms / 1000:.1f} s" if ms else "not measured"


def _markdown(bid, c, visits, found, diff, gap, eid, numbers) -> str:
    safe = lambda s: re.sub(r"[\[\]\r\n|]", " ", str(s))  # page text may not imitate a label or a table
    o = [f"# Site audit: {bid}", "", f"{c['at'][:10]}. Read {len(c['pages'])} pages{'' if c['complete'] else ', not the whole site'}; {c['sitemap_urls']} in the sitemap; "
         f"{c['robots_skipped']} skipped because robots.txt says so. Raw data (ev:{eid}).", ""]
    if gap:
        o += [f"- [gap] {safe(gap)}", ""]
    if diff:
        o += [f"## Since {diff['since']}", f"- [observed] {len(diff['fixed'])} fixed, {len(diff['new'])} new (ev:{eid})", *[f"- [observed] New: {safe(x)} (ev:{eid})" for x in diff["new"][:15]],
              *[f"- [observed] Fixed: {safe(x)} (ev:{eid})" for x in diff["fixed"][:15]], ""]
    o += ["## What to fix, most serious first"]
    for x in found:
        o += [f"### {x['problem']} ({x['severity']}, {x['pages']} page{'s' if x['pages'] > 1 else ''})", f"Fix: {x['fix']}.",
              *[f"- [observed] {safe(e['url'])} {safe(e['detail'])} (ev:{eid})" for e in x["examples"]], ""]
    if not found:
        o += ["Nothing found by these checks.", ""]
    if visits:
        o += ["## Opened as a phone", "One simulated visit each, on a slowed connection. Not Google's field data and not a Lighthouse score."]
        o += [f"- [observed] {safe(v['url'])}: main content {seconds(v['lcp_ms'])}, layout shift {v['cls']}, {v['kb']} KB (ev:{eid})" for v in visits if not v.get("error")] + [""]
    o += ["## Search and analytics", *([f"- {x}" for x in numbers] or ["- [gap] insufficient data: nothing imported"]), "",
          "Fixing these helps search engines read the site. It does not promise a ranking."]
    return "\n".join(o) + "\n"
