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

MS, OM = "2bf95edb4ebd37198ab7fd18b99ba95c2145ec64", "57ba6d395530823acbcd5d535be432d48b598a4e"
CONTRACT = {"input": "workspaces/<id>/context.md + evidence", "output": "draft artifact + handoff JSON"}
skills = {}


def add(name, path, source, commit, lic, status, reason="", limits=()):
    p = Path.home() / path[2:] if path.startswith("~/") else ROOT / path
    md = Path(longpath(p / "SKILL.md"))
    v = re.search(r"^\s*version:\s*[\"']?([\w.]+)", md.read_text(encoding="utf-8"), re.M) if md.is_file() else None
    skills[name] = {"path": path, "source": source, "commit": commit, "license": lic, "version": v.group(1) if v else "unversioned",
                    "status": status, "tree_hash": tree_hash(p) if md.is_file() else None, "reason": reason,
                    "limits": list(limits), "contract": CONTRACT}


for d in sorted((ROOT / "vendor/marketingskills/skills").iterdir()):
    paid = d.name in ("ads", "ad-creative")
    add(d.name, f"vendor/marketingskills/skills/{d.name}", "coreyhaines31/marketingskills", MS, "MIT",
        "optional" if paid else "adopted", "paid acquisition is off by default" if paid else "",
        ["knowledge only: run no bundled scripts", "partner tools it names are suggestions, never requirements"])

for d in sorted((ROOT / "vendor/openmarketing/skills").iterdir()):
    if not (d / "SKILL.md").is_file():
        continue
    use = d.name in ("startup-diagnosis", "market-research", "marketing-reporting")
    add(f"om:{d.name}", f"vendor/openmarketing/skills/{d.name}", "babakhalid/openmarketing", OM, "MIT",
        "adopted" if use else "optional",
        "" if use else "overlaps a primary skill, or needs the OpenMarketing runtime (Node <25)",
        ["supplemental framework only", "replace outputs/... paths with workspaces/<id>/..."])

V = "skills/"
add("demo-video", V + "demo-video", "isaaclins/demo-video-skill", "1b623a3f7b1ad551586886295f92ba0b7a2baab9",
    "MIT (bundled font attribution)", "adopted", "",
    ["demo renderer", "16:9 only, 60 s max", "dv needs uv; without it call scripts/build.py with the skill's own .venv",
     "ElevenLabs is paid: leave its key unset"])
add("product-launch-motion", V + "product-launch-motion", "AbubakrChan/product-launch-motion", "edbfb105382f21507bad895d8b5f6e0faa67487c",
    "MIT (sample films excluded by NOTICE)", "adopted", "",
    ["motion renderer", "overrides its creative license: no invented claims, customers, stories or numbers"])
add("video-talkcraft", "vendor/none", "Vincentwei1021/video-talkcraft", "c3e8c3326bb8add3324dc3e82dd91893adbf508f",
    "PolyForm-Noncommercial-1.0.0", "excluded", "license forbids commercial use without the author's authorization")

(ROOT / "config/registry.json").write_text(json.dumps({"audited": "2026-11-30", "skills": skills}, indent=1) + "\n",
                                           encoding="utf-8", newline="\n")
print({s: sum(x["status"] == s for x in skills.values()) for s in ("adopted", "optional", "excluded")})
