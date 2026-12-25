"""This repository is public. Nothing personal, and no project's own files, may be in it."""
import re
import subprocess
import unittest

from base import ROOT
from mos.core import SECRET

HOME_PATH = re.compile(r"(?:[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}|/Users/|/home/)(?!<|you\b|me\b)[A-Za-z0-9._-]+")
EMAIL = re.compile(r"[\w.+-]+@(?:gmail|outlook|hotmail|yahoo|icloud)\.com", re.I)


class Public(unittest.TestCase):
    def test_nothing_private_is_tracked(self):
        r = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        if r.returncode or not r.stdout:
            self.skipTest("not a git checkout")
        files = [f for f in r.stdout.split("\0") if f]
        own = [f for f in files if f.startswith(("workspaces/", "runtime/")) and not f.endswith(".gitkeep")]
        self.assertEqual(own, [])
        bad = []
        for f in files:
            if f.startswith(("vendor/", "tests/")) or not (ROOT / f).is_file():
                continue
            text = (ROOT / f).read_text(encoding="utf-8", errors="ignore")
            bad += [f"{f}: {m[0][:40]}" for rx in (HOME_PATH, EMAIL, SECRET) for m in rx.finditer(text)]
        self.assertEqual(bad, [])
