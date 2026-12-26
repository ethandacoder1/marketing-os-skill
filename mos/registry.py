"""Specialist registry and deterministic routing. A specialist that changed since audit is refused."""
from __future__ import annotations

import os
import re
from pathlib import Path

from .core import MosError, canonical, longpath, sha, sha_file

SKIP = {".git", "node_modules", ".venv", "__pycache__", ".pytest_cache"}


def tree_hash(p: Path) -> str:
    items = []
    for d, ds, fs in os.walk(longpath(p)):
        ds[:] = sorted(x for x in ds if x not in SKIP)
        for f in sorted(fs):
            q = Path(d, f)
            items.append([os.path.relpath(q, longpath(p)).replace("\\", "/"), sha_file(q)])
    return sha(canonical(items))


def location(ctx, e: dict) -> Path:
    if e["path"].startswith("~/"):
        return Path.home() / e["path"][2:]
    return ctx.root / e["path"]


def check(ctx, name: str) -> dict:
    e = ctx.config("registry.json")["skills"].get(name)
    if not e:
        raise MosError(f"{name} is not in the registry")
    if e["status"] != "adopted":
        raise MosError(f"{name} is {e['status']}: {e.get('reason', '')}")
    p = location(ctx, e)
    if not Path(longpath(p / "SKILL.md")).is_file():
        raise MosError(f"{name} is not installed at {e['path']}" + ("; run: python tools/install.py --video" if e["path"].startswith("skills/") else ""))
    if tree_hash(p) != e["tree_hash"]:
        raise MosError(f"{name} changed since it was audited; re-audit before use")
    return {"name": name, "skill_md": str(p / "SKILL.md"), "version": e["version"], "commit": e["commit"], "license": e["license"],
            "limits": e.get("limits", [])}


def verify_all(ctx) -> dict:
    out = {"ok": [], "problems": [], "not_adopted": []}
    for n, e in ctx.config("registry.json")["skills"].items():
        if e["status"] != "adopted":
            out["not_adopted"].append(n)
            continue
        try:
            check(ctx, n)
            out["ok"].append(n)
        except MosError as x:
            out["problems"].append(str(x))
    return out


def menu(ctx) -> dict[str, str]:
    """Every expert that may be used, with its own line on when to use it."""
    return {n: e["when"] for n, e in ctx.config("registry.json")["skills"].items() if e["status"] == "adopted"}


def _words(s: str) -> str:
    """Lower case, no punctuation, plurals folded: "Leads?" and "lead" are the same word."""
    return " " + " ".join(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in re.sub(r"[^a-z0-9]+", " ", s.lower()).split()) + " "


def route(ctx, bid: str, text: str, expert: str | None = None) -> dict:
    """Intent -> one workflow, one primary skill, at most three supporting skills. Keywords only guess: with no `expert`
    named, the whole menu comes back too, so the reader can choose better."""
    cfg = ctx.business_config(bid)
    words = _words(text)
    routes = ctx.config("routing.json")["routes"]
    scored = sorted(((sum(len(k) for k in r["keywords"] if _words(k) in words), -i, r) for i, r in enumerate(routes)), key=lambda x: x[:2])
    score, _, r = scored[-1]
    if expert:
        if expert not in menu(ctx):
            raise MosError(f"{expert} is not on the menu; run `experts`")
        r, score = next(x for x in routes if x["primary"] == expert), 1
    if not score:
        r = {"intent": "general", "role": "cmo", "workflow": ".claude/skills/marketing-os/references/workflows.md", "output": "campaigns/<date>-<topic>.md"}
    if r.get("module") and not cfg.get("modules", {}).get(r["module"]):
        raise MosError(f"module {r['module']!r} is off for {bid}; "
                       + ("it spends money, so the owner enables it in business.toml" if r["module"] == "ads" else
                          f"if the owner asked for this work, run: module {bid} {r['module']} on"))
    if r.get("phase", 1) > 1:
        phase_note = f"execution lands in Phase {r['phase']}; research and drafts only until then"
    else:
        phase_note = None
    support, skipped = [], []
    for n in r.get("supporting", [])[:3]:
        try:
            support.append(check(ctx, n))
        except MosError as e:
            skipped.append(str(e))
    base = ctx.ws(bid)
    first = [base / x for x in ("context.md", "business.toml", "voice.json")] + [ctx.data / "workspaces" / "notes.md"]
    choose = {} if expert else {"chosen_by": "keywords: only a guess" if score else "nothing matched",
                                "if_wrong": "pick the best fit from menu, then run route again with --expert <name>", "menu": menu(ctx)}
    return {"intent": r["intent"], "role": r["role"], "workflow": r["workflow"], "primary": check(ctx, r["primary"]) if r.get("primary") else None,
            "supporting": support, "skipped": skipped, "output": r["output"], "external_effect": bool(r.get("external")), "note": phase_note,
            "context_first": [p.as_posix() for p in first if p.is_file()], **choose}
