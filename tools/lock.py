"""Regenerate config/registry.json. Run ONLY after a reviewed audit: it re-pins whatever is on disk.
Usage: python tools/lock.py --i-audited-these"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mos.core import longpath  # noqa: E402
from mos.registry import tree_hash  # noqa: E402

if sys.argv[1:] != ["--i-audited-these"]:
    raise SystemExit(__doc__)

MS, OM = "52e78c716af775e50b80f72025413872aa0b09b5", "57ba6d395530823acbcd5d535be432d48b598a4e"
CONTRACT = {"input": "workspaces/<id>/context.md + evidence", "output": "draft artifact + handoff JSON"}
skills = {}


def when(text: str) -> str:
    """The expert's own words on when to use it, cut to one line for the menu."""
    m = re.search(r'^description:\s*"?(.+?)"?\s*$', text, re.M)
    s = re.sub(r"^(?:Use )?[Ww]hen (?:the user|you) (?:wants?|needs?)(?: to)? ", "", m[1] if m else "")
    return re.split(r"\. (?=[A-Z])", s)[0].rstrip(".")[:240]


def add(name, path, source, commit, lic, status, reason="", limits=(), use=""):
    p = Path.home() / path[2:] if path.startswith("~/") else ROOT / path
    md = Path(longpath(p / "SKILL.md"))
    text = md.read_text(encoding="utf-8") if md.is_file() else ""
    v = re.search(r"^\s*version:\s*[\"']?([\w.]+)", text, re.M)
    skills[name] = {"path": path, "source": source, "commit": commit, "license": lic, "version": v.group(1) if v else "unversioned",
                    "status": status, "tree_hash": tree_hash(p) if md.is_file() else None, "reason": reason, "when": use or when(text),
                    "limits": list(limits), "contract": CONTRACT}


for d in sorted((ROOT / "vendor/marketingskills/skills").iterdir()):
    paid = d.name in ("ads", "ad-creative")
    add(d.name, f"vendor/marketingskills/skills/{d.name}", "coreyhaines31/marketingskills", MS, "MIT",
        "optional" if paid else "adopted", "paid acquisition is off by default" if paid else "",
        ["knowledge only: run no bundled scripts", "partner tools it names are suggestions, never requirements"])

USE = {"startup-diagnosis": "to know what to fix first, or why nobody is buying: the one thing holding the project back",
       "market-research": "to size a market or check demand for an idea before building it",
       "marketing-reporting": "a report on what changed, what worked and what to do next"}
for d in sorted((ROOT / "vendor/openmarketing/skills").iterdir()):
    if not (d / "SKILL.md").is_file():
        continue
    use = d.name in ("startup-diagnosis", "market-research", "marketing-reporting")
    add(f"om:{d.name}", f"vendor/openmarketing/skills/{d.name}", "babakhalid/openmarketing", OM, "MIT",
        "adopted" if use else "optional",
        "" if use else "overlaps a primary skill, or needs the OpenMarketing runtime (Node <25)",
        ["supplemental framework only", "replace outputs/... paths with workspaces/<id>/..."], USE.get(d.name, ""))

V = "skills/"
add("demo-video", V + "demo-video", "isaaclins/demo-video-skill", "1b623a3f7b1ad551586886295f92ba0b7a2baab9",
    "MIT (bundled font attribution)", "adopted", "",
    ["demo renderer", "16:9 only, 60 s max", "dv needs uv; without it call scripts/build.py with the skill's own .venv",
     "ElevenLabs is paid: leave its key unset"], "a screen recording of a working feature on a real site")
add("product-launch-motion", V + "product-launch-motion", "AbubakrChan/product-launch-motion", "edbfb105382f21507bad895d8b5f6e0faa67487c",
    "MIT (sample films excluded by NOTICE)", "adopted", "",
    ["motion renderer", "overrides its creative license: no invented claims, customers, stories or numbers"],
    "a launch video, vertical ad, reel or motion piece drawn by code")
add("video-talkcraft", "vendor/none", "Vincentwei1021/video-talkcraft", "c3e8c3326bb8add3324dc3e82dd91893adbf508f",
    "PolyForm-Noncommercial-1.0.0", "excluded", "license forbids commercial use without the author's authorization")

(ROOT / "config/registry.json").write_text(json.dumps({"audited": "2026-12-26", "skills": skills}, indent=1) + "\n",
                                           encoding="utf-8", newline="\n")
print({s: sum(x["status"] == s for x in skills.values()) for s in ("adopted", "optional", "excluded")})
