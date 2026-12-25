"""The security limit, demonstrated rather than asserted.

These tests PASS while the hole exists. They show what a program running as the owner's Windows user can do today.
When credential isolation is built they must be inverted: the same attack has to fail. Everything runs in a throwaway root."""
import subprocess
from pathlib import Path

from base import Case, approvals


class SameUserAttacker(Case):
    def test_replacing_the_pinned_key_forges_an_approval(self):
        self.ready()
        a = self.post()
        mine = self.tmp / "attacker"
        subprocess.run([approvals.ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-f", str(mine)], check=True)
        pub = " ".join(Path(str(mine) + ".pub").read_text().split()[:2])
        self.ctx.db.execute("UPDATE meta SET value=? WHERE key='owner_pubkey'", (pub,))
        self.sign("acme", a, mine)
        self.assertEqual(approvals.execute(self.ctx, "acme", a)["status"], "verified")
        self.assertEqual(self.sent(), 1)  # only a mock today, which is why no real write adapter may ship yet

    def test_the_tool_itself_offers_no_such_route(self):
        self.ready()
        with self.assertRaises(Exception):
            approvals.pin_owner(self.ctx, (self.tmp / "k.pub").read_text())
