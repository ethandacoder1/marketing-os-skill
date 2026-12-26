import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(os.environ.get("MOS_TOOLS_ROOT") or ROOT)  # tools/mutate.py tests a copy of the code, without the large video tools in it
place = lambda c, e: (TOOLS if e["path"].startswith("skills/") else ROOT) / e["path"]
sys.path.insert(0, str(ROOT))

from mos import adapters, approvals, workspace  # noqa: E402
from mos.core import Ctx, now  # noqa: E402

HTML = (b"<html><head><title>Acme Cards</title><meta name='description' content='Study cards'></head><body><h1>Study faster</h1>"
        b"<p>" + b"Acme makes flash cards from lecture notes for busy students. " * 8 + b"</p><p>$9.99/mo</p>"
        b"<a href='/pricing'>Pricing</a><a href='https://evil.example/x'>x</a></body></html>")


def site(pages=None):
    pages = pages if pages is not None else {"/": HTML, "/pricing": HTML}

    def get(url, domains, policy):
        path = "/" + url.split("/", 3)[3]
        if path == "/robots.txt":
            return (200, url, "text/plain", pages["/robots.txt"]) if "/robots.txt" in pages else (404, url, "", b"")
        return (200, url, "text/html", pages[path]) if path in pages else (404, url, "", b"")
    return get


class Case(unittest.TestCase):
    """A throwaway project root with its own database and, on request, a throwaway owner key."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mos-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        shutil.copytree(ROOT / "config", self.tmp / "config")
        self.prices({"test/gen": ("1.00", "generation"), "test/api": ("1.00", "api")})
        self.ctx = Ctx(self.tmp)
        self.addCleanup(self.ctx.close)

    def prices(self, items, **extra):
        f = self.tmp / "config" / "provider_prices.json"
        f.write_text(json.dumps({"prices": {k: {"usd_per_unit": p, "kind": kind, "retry_allowance": 0, "enabled": True,
                                                "verified_at": now().date().isoformat(), **extra} for k, (p, kind) in items.items()}}))

    def onboard(self, bid="acme", domain="acme-cards.com", **kw):
        return workspace.onboard(self.ctx, bid, f"https://{domain}/", site(**kw), lambda s: None)

    def edit(self, bid, old, new, name="business.toml"):
        p = self.ctx.ws(bid, name)
        t = p.read_text(encoding="utf-8")
        self.assertIn(old, t)
        p.write_text(t.replace(old, new), encoding="utf-8", newline="\n")

    def owner(self):
        self.key = self.tmp / "k"
        subprocess.run([approvals.ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-f", str(self.key)], check=True)
        approvals.pin_owner(self.ctx, Path(str(self.key) + ".pub").read_text())

    def sign(self, bid, aid, key=None):
        m = approvals.get(self.ctx, bid, aid)["manifest"].encode()
        approvals.record_approval(self.ctx, bid, aid, approvals.sign(m, key or self.key))

    def approve_profile(self, bid="acme"):
        aid = workspace.stage_profile(self.ctx, bid)
        self.sign(bid, aid)
        self.assertEqual(approvals.execute(self.ctx, bid, aid)["status"], "verified")

    def ready(self, bid="acme", domain="acme-cards.com", budget=10, account="acct-1"):
        """Onboarded, owner pinned, account mapped, profile approved."""
        self.onboard(bid, domain)
        if not hasattr(self, "key"):
            self.owner()
        self.edit(bid, "monthly_budget_usd = 0 ", f"monthly_budget_usd = {budget} ")
        self.edit(bid, "allowed_accounts = []", f'allowed_accounts = ["mock:{account}"]')
        adapters.add_account(self.ctx, bid, "mock", account, "write")
        self.approve_profile(bid)

    def post(self, bid="acme", account="acct-1", **payload):
        return approvals.stage(self.ctx, bid, "social.publish", account, {"text": "hello", **payload})

    def sent(self):
        f = self.tmp / "runtime" / "mock_outbox.jsonl"
        return len(f.read_text().splitlines()) if f.exists() else 0
