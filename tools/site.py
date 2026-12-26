"""Copies the real routing table and claim rules into the landing page, so its demos run the product's own rules.
usage: python tools/site.py     (tests/test_site.py fails when the page is out of date)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mos import claims  # noqa: E402

DESKS = {"What to fix first": "diagnose plan council psychology", "Ideas": "ideas", "Brand and audience": "context", "Research": "research market-size competitors teardown",
         "Social posts": "social", "Writing": "content copy edit", "Communities": "organic directories", "Partners and creators": "partners influencers referral",
         "Press and events": "pr events", "Launches": "launch", "Demo videos": "demo-video", "Video ads": "video video-plan image", "Leads": "leads sales revops",
         "Cold email": "outreach", "Email lists": "emails sms lead-magnet free-tool", "Google and app stores": "seo schema structure pages-at-scale links aso", "AI search": "geo",
         "Landing pages": "cro versus-page signup onboarding paywall popup ab-test", "Prices and offers": "pricing offer churn",
         "Reports": "report analytics conversion-tracking attribution loop", "Paid ads": "ads"}


def build() -> str:
    routes = json.loads((ROOT / "config" / "routing.json").read_text(encoding="utf-8"))["routes"]
    desk = {i: n for n, (_, ids) in enumerate(DESKS.items()) for i in ids.split()}
    data = {"desks": list(DESKS), "routes": [{"desk": desk[r["intent"]], "keywords": r["keywords"], "skill": r["primary"].removeprefix("om:"), "output": r["output"],
                                              **({"off": True} if r.get("phase") else {})} for r in routes],
            "rules": [{"kind": k, "why": why, "rx": rx, "i": ci} for k, why, rx, ci in claims.RULES], "label": claims.LABEL.pattern}
    return "// Made by tools/site.py from config/routing.json and mos/claims.py. Do not edit.\nwindow.MOS = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n"


if __name__ == "__main__":
    (ROOT / "site" / "data.js").write_text(build(), encoding="utf-8", newline="\n")
    print("site/data.js written")
