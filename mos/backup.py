"""Backups you can trust: each one is restored to a scratch folder and checked before it counts."""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

from . import audit
from .core import MosError, iso, now, sha, sha_file

KEEP = 14
BIG = 20_000_000
SKIP_DIRS = {"out", "cache", "build", "shots", "__pycache__"}  # made again by a render or a capture


def folder(ctx) -> Path:
    return ctx.data / "runtime" / "backups"


def make(ctx) -> dict:
    d = folder(ctx)
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"mos-{now():%Y%m%d-%H%M%S}.zip"
    n = 1
    while out.exists():
        n += 1
        out = d / f"mos-{now():%Y%m%d-%H%M%S}-{n}.zip"
    part, names, left_out = out.with_suffix(".part"), {}, []
    try:
        with tempfile.TemporaryDirectory() as t, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            snap = Path(t, "db")
            with closing(sqlite3.connect(snap)) as c:  # a consistent copy even while something else is writing
                ctx.db.backup(c)
            files = [(snap, "runtime/marketing_os.db")]
            for base, top in ((ctx.data, "workspaces"), (ctx.root, "config")):
                for p in sorted((base / top).rglob("*")):
                    rel = p.relative_to(base)
                    if not p.is_file() or p.is_symlink():
                        continue
                    if p.stat().st_size > BIG or (len(rel.parts) > 3 and rel.parts[2] == "assets" and SKIP_DIRS & set(rel.parts[3:])):
                        left_out.append(rel.as_posix())
                        continue
                    files.append((p, rel.as_posix()))
            for p, name in files:
                data = p.read_bytes()
                names[name] = sha(data)
                z.writestr(name, data)
            z.writestr("manifest.json", json.dumps({"made": iso(), "files": names, "left_out": left_out}, indent=1))
        with tempfile.TemporaryDirectory() as t:
            check = restore(part, Path(t, "r"))
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    old = sorted(d.glob("mos-*.zip"))[:-KEEP]
    for p in old:
        p.unlink()
    return {"backup": out.relative_to(ctx.data).as_posix(), "files": len(names), "tested": check["audit"], "left_out": len(left_out),
            "note": "on this computer only; copy it somewhere else to survive a lost disk"}


def restore(archive: Path, to: Path) -> dict:
    """Into a new, empty folder. It never writes over the working copy."""
    if to.exists() and any(to.iterdir()):
        raise MosError("restore needs an empty or new folder")
    try:
        z = zipfile.ZipFile(archive)
        m = json.loads(z.read("manifest.json"))["files"]
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        raise MosError(f"not a usable backup: {e}") from None
    with z:
        base = to.resolve()
        if set(z.namelist()) != {*m, "manifest.json"}:
            raise MosError("the backup's contents do not match its list")
        for name in m:
            p = (base / name).resolve()
            if base not in p.parents:
                raise MosError(f"unsafe path in the backup: {name}")
        try:
            for name, h in m.items():
                p = base / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(z.read(name))
                if sha_file(p) != h:
                    raise MosError(f"damaged in the backup: {name}")
        except (zipfile.BadZipFile, MosError) as e:
            shutil.rmtree(base, True)
            raise MosError(str(e)) from None
    with closing(sqlite3.connect(base / "runtime" / "marketing_os.db")) as c:
        c.row_factory = sqlite3.Row
        if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or c.execute("PRAGMA foreign_key_check").fetchone():
            raise MosError("the restored database is damaged")
        ok, detail = audit.verify(c)
    if not ok:
        raise MosError(f"the restored audit log is broken: {detail}")
    return {"restored_to": str(base), "files": len(m), "audit": detail}


def forget(ctx) -> int:
    """A person who asked to be erased must not survive in old backups."""
    old = list(folder(ctx).glob("mos-*.zip")) if folder(ctx).is_dir() else []
    if old:
        make(ctx)
        for p in old:
            p.unlink(missing_ok=True)
    return len(old)
