"""The landing page: its demos use the product's real rules, and nothing on it is broken or phones home."""
import importlib.util
import re
import unittest

from base import ROOT
from mos import claims

SITE = ROOT / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")


class Site(unittest.TestCase):
    def test_demo_data_is_current(self):
        spec = importlib.util.spec_from_file_location("site_tool", ROOT / "tools" / "site.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual((SITE / "data.js").read_text(encoding="utf-8"), m.build(), "run: python tools/site.py")

    def test_every_local_link_and_file_exists(self):
        ids = set(re.findall(r'\bid="([^"]+)"', HTML))
        for u in re.findall(r'(?:href|src|poster)="([^"]+)"', HTML):
            if u.startswith("#"):
                self.assertIn(u[1:], ids)
            elif not re.match(r"https://|data:|mailto:", u):
                self.assertTrue((SITE / u).is_file(), u)

    def test_only_fonts_come_from_elsewhere(self):
        css = (SITE / "style.css").read_text(encoding="utf-8")
        loaded = re.findall(r'<(?:script|link(?! rel="canonical")|img|video|source|iframe)[^>]+(?:src|href)="(https://[^/"]+)', HTML) + re.findall(r"url\(['\"]?(https://[^/)]+)", css)
        self.assertLessEqual(set(loaded), {"https://fonts.googleapis.com", "https://fonts.gstatic.com"})
        self.assertNotRegex((SITE / "main.js").read_text(encoding="utf-8"), r"fetch\(|XMLHttpRequest|sendBeacon|document\.cookie")

    def test_the_page_passes_its_own_claim_rules(self):
        body = re.sub(r'(?s)<(script|style)\b.*?</\1>|<[^>]+data-sample[^>]*>.*?</(?:p|div|button|textarea|article)>|<!--.*?-->', "", HTML)
        text = re.sub(r"<[^>]+>", " ", body)
        self.assertEqual([x for x in claims.check_text(text, {}) if "line" in x and "numeric claim without" not in x], [])
