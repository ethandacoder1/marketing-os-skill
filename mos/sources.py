"""Where this computer already knows about a project: Claude's memory notes and the code folders Claude has worked in.

Returns places to read, never their contents, so another project's facts are not pulled in by accident."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .core import MosError

LOOK = ("README.md", "CLAUDE.md", "AGENTS.md", "package.json", "index.html")
MAX_FOLDERS = 400


def home() -> Path:
    return Path(os.environ.get("MOS_HOME") or Path.home())


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _names(names: list[str]) -> list[str]:
    """"HarborLog.com" and "harbor log" both become harborlog."""
    out = [_norm(re.sub(r"^(https?://)?(www\.)?", "", n.strip().lower()).split("/")[0].rsplit(".", 1)[0]) for n in names]
    out = list(dict.fromkeys(x for x in out if len(x) >= 3))
    if not out:
        raise MosError("give the project's name or website, at least three letters")
    return out


def _head(p: Path, size: int = 6000) -> str:
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read(size)
    except OSError:
        return ""


def _folders() -> list[Path]:
    """Folders Claude Code has been opened in, plus the git folders beside them. Only the folder names are used from Claude's settings file."""
    try:
        known = list(json.loads((home() / ".claude.json").read_text(encoding="utf-8")).get("projects", {}))
    except (OSError, ValueError, AttributeError):
        known = []
    out: dict[str, Path] = {}
    for k in known:
        p = Path(k)
        near = [p]
        if p.parent not in (home(), p) and p.parent.parent != p.parent:  # not everything in the home folder or at the top of a drive
            try:
                near += [x for x in p.parent.iterdir() if (x / ".git").exists()]
            except OSError:
                pass
        for x in near:
            if x.is_dir():
                out.setdefault(str(x).lower(), x)
    return list(out.values())[:MAX_FOLDERS]


def find(names: list[str]) -> dict:
    want = _names(names)
    hit = lambda s: any(w in _norm(s) for w in want)
    repos = []
    for d in _folders():
        m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?\s*$", _head(d / ".git" / "config"), re.M)
        why = "folder name" if hit(d.name) else "GitHub name" if m and hit(m[1]) else next((f for f in LOOK if hit(_head(d / f))), None)
        if why:
            repos.append({"path": d.as_posix(), "github": m[1] if m else None, "matched": why})
    rank = {"folder name": 0, "GitHub name": 0}
    repos.sort(key=lambda r: (rank.get(r["matched"], 1), len(r["path"])))
    notes = []
    for f in sorted((home() / ".claude" / "projects").glob("*/memory/*.md")):
        t = _head(f, 20000)
        if f.name != "MEMORY.md" and (hit(f.stem) or hit(t)):
            d = re.search(r"(?m)^description:\s*(.+)$", t)
            notes.append({"path": f.as_posix(), "about": d[1].strip()[:160] if d else f.stem})
    return {"looked_for": want, "code": repos[:12], "memory": notes[:40],
            "also_check": ["the folder this chat is in", "the live website, rendered in a browser", "past chats, if this app can search them",
                           "`gh repo list` when no local folder matched"],
            "found": bool(repos or notes)}
