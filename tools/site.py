"""Copies the real routing table and claim rules into the landing page, so its demos run the product's own rules.
usage: python tools/site.py     (tests/test_site.py fails when the page is out of date)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mos import workspace  # noqa: E402

DESKS = {"diagnose": "What to fix first", "context": "Brand and audience", "research": "Research", "social": "Social posts", "organic": "Communities",
         "demo-video": "Demo videos", "video": "Video ads", "leads": "Leads", "outreach": "Cold email", "seo": "Site audits", "geo": "AI search",
         "cro": "Landing pages", "report": "Reports", "ads": "Paid ads"}


def build() -> str:
    routes = json.loads((ROOT / "config" / "routing.json").read_text(encoding="utf-8"))["routes"]
    data = {"routes": [{"desk": DESKS[r["intent"]], "keywords": r["keywords"], "skill": r["primary"].removeprefix("om:"), "output": r["output"],
                        **({"off": True} if r.get("phase") else {})} for r in routes],
            "rules": {k: getattr(workspace, k).pattern for k in ("NUMERIC_CLAIM", "OVERCLAIM", "LABEL")}}
    return "// Made by tools/site.py from config/routing.json and mos/workspace.py. Do not edit.\nwindow.MOS = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n"


if __name__ == "__main__":
    (ROOT / "site" / "data.js").write_text(build(), encoding="utf-8", newline="\n")
    print("site/data.js written")
