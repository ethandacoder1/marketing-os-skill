"""Read-only fetcher for a business's own public pages. HTTPS only, domain-locked, robots-aware."""
from __future__ import annotations

import ipaddress
import re
import socket
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

from .core import MosError

UA = "marketing-os/0.1 (owned-site audit)"


def clean_url(url: str) -> str:
    u = urlsplit(url.strip())
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.port not in (None, 443):
        raise MosError(f"only plain https URLs on the standard port are allowed: {url!r}")
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z0-9-]{2,}", u.hostname) or u.hostname.replace(".", "").isdigit():
        raise MosError(f"not a public domain name: {u.hostname!r}")
    return urlunsplit(("https", u.hostname, u.path or "/", u.query, ""))


def assert_allowed(url: str, domains: list[str]) -> str:
    url = clean_url(url)
    host = urlsplit(url).hostname
    if host not in domains and not (host.startswith("www.") and host[4:] in domains):
        raise MosError(f"{host} is not in allowed_domains")
    return url


def assert_link(url: str, cfg: dict) -> bool:
    """A link we may print. True when it is the project's own site, so it must be trackable; False for a listed outside page, such as an app store."""
    host = urlsplit(clean_url(url)).hostname.removeprefix("www.")
    if host in cfg["allowed_domains"]:
        return True
    if host in [d.removeprefix("www.") for d in cfg.get("link_domains", [])]:
        return False
    raise MosError(f"{host} is not in allowed_domains or link_domains")


LOCAL_APP = re.compile(r"http://(?:localhost|127\.0\.0\.1):\d{2,5}")


def local_app(cfg: dict) -> str | None:
    """A copy of the app running on this machine, which may be filmed. Never any other address."""
    u = cfg.get("local_app")
    if u and not LOCAL_APP.fullmatch(u):
        raise MosError('local_app must look like "http://localhost:5173"')
    return u or None


def assert_public(host: str):
    try:
        ips = {i[4][0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except socket.gaierror as e:
        raise MosError(f"cannot resolve {host}: {e}") from None
    for ip in ips:
        if not ipaddress.ip_address(ip.split("%")[0]).is_global:
            raise MosError(f"{host} resolves to a non-public address")


class _Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, domains):
        self.domains = domains

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        assert_public(urlsplit(assert_allowed(newurl, self.domains)).hostname)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url: str, domains: list[str], policy: dict) -> tuple[int, str, str, bytes]:
    """-> (status, final_url, content_type, body)"""
    url = assert_allowed(url, domains)
    assert_public(urlsplit(url).hostname)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Redirects(domains))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,text/plain,application/xml"})
    try:
        with opener.open(req, timeout=policy["timeout_sec"]) as r:
            body = r.read(policy["max_bytes"] + 1)
            if len(body) > policy["max_bytes"]:
                raise MosError(f"{url} is larger than {policy['max_bytes']} bytes")
            return r.status, r.url, r.headers.get("Content-Type", ""), body
    except urllib.error.HTTPError as e:
        return e.code, url, "", b""
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise MosError(f"fetch failed for {url}: {e}") from None


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.meta, self.heads, self.links, self.text = "", {}, [], [], []
        self._tag, self._skip = None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        if tag == "br" and self._tag and self.heads:
            self.heads[-1][1] += " "
        if tag == "meta":
            k = a.get("name") or a.get("property")
            if k and a.get("content"):
                self.meta.setdefault(k.lower(), a["content"].strip())
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag in ("h1", "h2", "h3"):
            self.heads.append([tag, ""])
        if tag in ("title", "h1", "h2", "h3"):
            self._tag = tag

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self._skip:
            self._skip -= 1
        if tag == self._tag:
            self._tag = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._tag == "title":
            self.title += data
        else:
            if self._tag and self.heads:
                self.heads[-1][1] += data
            if data.strip():
                self.text.append(data.strip())

    def facts(self) -> dict:
        ws = lambda s: " ".join(s.split())
        text = ws(" ".join(self.text))
        return {"title": ws(self.title), "description": self.meta.get("description", ""),
                "og_title": self.meta.get("og:title", ""),
                "headings": [{"level": t, "text": ws(x)} for t, x in self.heads if x.strip()][:40],
                "prices": sorted(set(re.findall(r"[$€£]\s?\d[\d,]*(?:\.\d{2})?(?:\s?/\s?\w+)?", text)))[:20],
                "text_chars": len(text), "client_rendered_suspect": len(text) < 200}


def parse(body: bytes) -> tuple[dict, list[str]]:
    p = Page()
    p.feed(body.decode("utf-8", "replace"))
    return p.facts(), p.links


def crawl(start: str, domains: list[str], policy: dict, fetcher=get, sleep=time.sleep) -> list[dict]:
    """A small polite sample: the start page, then internal links that look commercially relevant."""
    start = assert_allowed(start, domains)
    robots = urllib.robotparser.RobotFileParser()
    status, _, _, body = fetcher(urljoin(start, "/robots.txt"), domains, policy)
    if status >= 500 or status in (401, 403):
        raise MosError(f"robots.txt returned {status}; treated as disallow")
    robots.parse(body.decode("utf-8", "replace").splitlines() if status == 200 else [])
    queue, seen, out = [start], set(), []
    while queue and len(out) < policy["max_pages"]:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        if not robots.can_fetch(UA, url):
            out.append({"url": url, "status": "robots_disallowed"})
            continue
        sleep(policy["delay_sec"])
        status, final, ctype, body = fetcher(url, domains, policy)
        page = {"url": final, "status": status}
        out.append(page)
        if status != 200 or "html" not in ctype:
            continue
        page["body"] = body
        page["facts"], links = parse(body)
        found = set()
        for href in links:
            try:
                found.add(assert_allowed(urljoin(final, href), domains))
            except (MosError, ValueError):
                continue
        rank = lambda u: (not re.search(r"pric|feature|about|product|how|faq|service", u), len(u), u)
        queue += sorted((u for u in found if not urlsplit(u).query), key=rank)
    return out
