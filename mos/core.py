"""Context, paths, hashing, validation, redaction. No side effects on import."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import tomllib
from pathlib import Path, PureWindowsPath


class MosError(Exception):
    """Expected, user-facing failure. Everything fails closed through this."""


SLUG = re.compile(r"[a-z][a-z0-9-]{1,39}")
RESERVED = {"con", "prn", "aux", "nul", "all", "global"} | {f"{p}{i}" for p in ("com", "lpt") for i in range(10)}
SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?i:(?:api[_-]?key|secret|password|access[_-]?token)\s*[:=]\s*[\"']?[^\s\"'<>{}]{12,}))"
)


def find_root() -> Path:
    if os.environ.get("MOS_ROOT"):
        return Path(os.environ["MOS_ROOT"]).resolve()
    root = Path(__file__).resolve().parents[1]
    if not (root / "config" / "policy.toml").is_file():
        raise MosError("project root not found (config/policy.toml missing)")
    return root


def find_data(root: Path) -> Path:
    """Where projects and the database live. Beside the code, unless a one-line `.data-folder` file says otherwise.
    A plugin's own folder is replaced at every update, so there they go in the home folder."""
    if os.environ.get("MOS_DATA"):
        return Path(os.environ["MOS_DATA"]).resolve()
    f = root / ".data-folder"
    if f.is_file():
        p = Path(f.read_text(encoding="utf-8").strip()).expanduser()
        if not p.is_absolute() or not p.is_dir():
            raise MosError(f"the folder named in .data-folder is missing: {p}")
        return p.resolve()
    return Path.home() / ".marketing-os" if "plugins" in root.parts and {"cache", "marketplaces"} & set(root.parts) else root


def longpath(p: Path) -> str:
    """Windows' 260-character limit breaks deep vendor paths; the \\\\?\\ prefix lifts it."""
    s = os.path.abspath(p)
    return "\\\\?\\" + s if sys.platform == "win32" and not s.startswith("\\\\") else s


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(t: dt.datetime | None = None) -> str:
    return (t or now()).isoformat()


def parse_time(s: str) -> dt.datetime:
    try:
        t = dt.datetime.fromisoformat(s)
    except (TypeError, ValueError):
        raise MosError(f"invalid ISO timestamp: {s!r}") from None
    if t.tzinfo is None:
        raise MosError(f"timestamp needs an explicit UTC offset: {s!r}")
    return t.astimezone(dt.timezone.utc)


def canonical(obj) -> bytes:
    """One byte representation per value, so a hash covers the exact payload."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(longpath(p), "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return "sha256:" + h.hexdigest()


def redact(s: str) -> str:
    return SECRET.sub("[REDACTED]", s)


def check_slug(s: str) -> str:
    if not isinstance(s, str) or not SLUG.fullmatch(s) or s in RESERVED:
        raise MosError(f"invalid business id {s!r}: lowercase letters, digits, hyphens; 2-40 characters")
    return s


class Ctx:
    """Everything hangs off one project root; tests use a temporary root."""

    def __init__(self, root: Path | None = None, data: Path | None = None):
        self.root = (root or find_root()).resolve()
        self.data = (data or (self.root if root else find_data(self.root))).resolve()
        self.policy = tomllib.loads((self.root / "config" / "policy.toml").read_text(encoding="utf-8"))
        from . import db
        self.db = db.connect(self.data / "runtime" / "marketing_os.db")

    def close(self):
        self.db.close()

    def config(self, name: str):
        return json.loads((self.root / "config" / name).read_text(encoding="utf-8"))

    def ws(self, bid: str, *parts: str) -> Path:
        """A path inside one business workspace. Traversal and links out are refused."""
        base = (self.data / "workspaces" / check_slug(bid)).resolve()
        # Windows spellings are read the same way on every system, so a refusal does not depend on where this runs.
        p = base.joinpath(*(str(x).replace("\\", "/") for x in parts)).resolve()
        if os.name != "nt" and any(PureWindowsPath(x).drive for x in parts):
            raise MosError(f"path escapes workspace {bid}: {'/'.join(map(str, parts))}")
        if p != base and base not in p.parents:
            raise MosError(f"path escapes workspace {bid}: {'/'.join(parts)}")
        return p

    def rel(self, bid: str, p: Path) -> str:
        return p.resolve().relative_to(self.ws(bid)).as_posix()

    def require_business(self, bid: str):
        check_slug(bid)
        row = self.db.execute("SELECT * FROM businesses WHERE id=?", (bid,)).fetchone()
        if not row:
            raise MosError(f"unknown business {bid!r}; run: onboard {bid} https://domain, or onboard {bid} --about \"what it is\"")
        return row

    def business_config(self, bid: str) -> dict:
        self.require_business(bid)
        try:
            cfg = tomllib.loads(self.ws(bid, "business.toml").read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise MosError(f"business.toml unreadable for {bid}: {e}") from None
        if cfg.get("id") != bid:
            raise MosError(f"business.toml id {cfg.get('id')!r} does not match workspace {bid!r}")
        return cfg
