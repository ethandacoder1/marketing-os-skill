"""Stage -> owner signs -> execute once.

The drafting agent can stage. Only the holder of the owner's passphrase can produce a valid
signature, and the executor checks that signature (Ed25519 via ssh-keygen -Y) over the exact
manifest bytes. See SECURITY.md for what this does not protect against."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from . import adapters, audit, budget, claims, kill
from .core import MosError, canonical, iso, now, parse_time, sha, sha_file
from .db import tx

NAMESPACE, PRINCIPAL = "marketing-os-approval", "owner"
LOCAL_TYPES = {"profile.approve", "policy.resume", "asset.approve"}  # change local state only, never leave this machine


def ssh_keygen() -> str:
    native = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "OpenSSH", "ssh-keygen.exe")
    exe = str(native) if sys.platform == "win32" and native.is_file() else shutil.which("ssh-keygen")
    if not exe:
        raise MosError("ssh-keygen not found; approvals cannot be signed or verified")
    return exe


def owner_dir() -> Path:
    return Path(os.environ.get("MOS_OWNER_DIR") or Path.home() / ".marketing-os-owner")


def owner_key() -> Path:
    return owner_dir() / "owner_ed25519"


def key_is_protected(key: Path) -> bool:
    r = subprocess.run([ssh_keygen(), "-y", "-P", "", "-f", str(key)], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
    return r.returncode != 0


def pin_owner(ctx, pubkey: str):
    """Trust on first use: the first key is pinned and the code offers no way to replace it."""
    parts = pubkey.split()
    if len(parts) < 2 or parts[0] != "ssh-ed25519":
        raise MosError("owner key must be ed25519")
    with tx(ctx.db) as c:
        if c.execute("SELECT 1 FROM meta WHERE key='owner_pubkey'").fetchone():
            raise MosError("an owner key is already pinned; it cannot be replaced from here")
        c.execute("INSERT INTO meta VALUES('owner_pubkey',?)", (" ".join(parts[:2]),))
        audit.log(c, "owner", "owner.pin", key_hash=sha(parts[1].encode()))


def sign(manifest: bytes, key: Path) -> str:
    with tempfile.TemporaryDirectory() as d:
        f = Path(d, "manifest")
        f.write_bytes(manifest)
        r = subprocess.run([ssh_keygen(), "-Y", "sign", "-f", str(key), "-n", NAMESPACE, str(f)])
        sig = Path(d, "manifest.sig")
        if r.returncode or not sig.is_file():
            raise MosError("signing failed or was canceled; nothing was approved")
        return sig.read_text()


def signature_valid(ctx, manifest: bytes, signature: str | None) -> bool:
    row = ctx.db.execute("SELECT value FROM meta WHERE key='owner_pubkey'").fetchone()
    if not row or not signature:
        return False
    with tempfile.TemporaryDirectory() as d:
        Path(d, "signers").write_bytes(f'{PRINCIPAL} namespaces="{NAMESPACE}" {row["value"]}\n'.encode())
        Path(d, "sig").write_bytes(signature.encode())
        r = subprocess.run([ssh_keygen(), "-Y", "verify", "-f", str(Path(d, "signers")), "-I", PRINCIPAL, "-n", NAMESPACE,
                            "-s", str(Path(d, "sig"))], input=manifest, capture_output=True, timeout=30)
        return r.returncode == 0


def policy_hash(ctx) -> str:
    return sha_file(ctx.root / "config" / "policy.toml")


def _words(payload) -> str:
    """Every piece of text in a payload, whatever it is called."""
    if isinstance(payload, dict):
        return "\n".join(_words(v) for v in payload.values())
    if isinstance(payload, (list, tuple)):
        return "\n".join(map(_words, payload))
    return payload if isinstance(payload, str) else ""


def stage(ctx, bid: str, type_: str, account_id: str, payload: dict, assets: list[str] | None = None,
          scheduled_at: str | None = None, max_cost_usd=0, reservation: str | None = None,
          task_id: str | None = None, staged_by: str = "agent") -> str:
    from . import outreach, workspace
    ctx.require_business(bid)
    local = type_ in LOCAL_TYPES
    if not local:
        kill.check(ctx, bid)
        workspace.require_approved_profile(ctx, bid)
        adapters.check_account(ctx, bid, type_, account_id)
    if type_ == "outreach.email":
        outreach.check(ctx, bid, payload)
    elif not local:  # nothing the public will read is even queued with an unproven claim in it
        bad = claims.check_text(_words(payload), claims.known(ctx, bid), public=True)
        if bad:
            raise MosError("claims: " + "; ".join(bad))
    if type_ in HANDOFF and (set(payload) != {"text", "platform", "campaign"} or not str(payload["text"]).strip()):
        raise MosError("a Buffer draft has text, platform and campaign")
    if scheduled_at:
        parse_time(scheduled_at)
    sweep(ctx, bid)
    when = scheduled_at or None
    files = {}
    for a in assets or []:
        p = ctx.ws(bid, a)
        if not p.is_file():
            raise MosError(f"asset not found in workspace: {a}")
        files[ctx.rel(bid, p)] = sha_file(p)
    phash = sha(canonical({"type": type_, "account_id": account_id, "payload": payload, "scheduled_at": when}))
    blocking = "('pending','approved')" if local else "('pending','approved','executing','verified','unknown_outcome')"
    aid = "a-" + uuid.uuid4().hex[:12]
    with tx(ctx.db) as c:
        dup = next((r for r in c.execute(f"SELECT id,status,manifest FROM actions WHERE business_id=? AND type=? AND status IN {blocking}",
                                         (bid, type_)) if json.loads(r["manifest"])["payload_hash"] == phash), None)
        if dup:
            raise MosError(f"duplicate of {dup['id']} ({dup['status']}); not staged again")
        manifest = canonical({
            "action_id": aid, "business_id": bid, "type": type_, "account_id": account_id, "payload_hash": phash,
            "asset_hashes": files, "scheduled_at": when, "max_cost_usd": str(max_cost_usd), "reservation": reservation,
            "staged_by": staged_by, "staged_at": iso(), "policy_hash": policy_hash(ctx),
            "expires_at": iso(now() + dt.timedelta(hours=ctx.policy["approval"]["ttl_hours"])),
            "audit_head": audit.head(c)})
        c.execute("INSERT INTO actions VALUES(?,?,?,?,'pending',?,?,?,NULL,NULL,NULL,?)",
                  (aid, bid, task_id, type_, manifest.decode(), canonical(payload).decode(), staged_by, iso()))
        audit.log(c, staged_by, "action.stage", bid, id=aid, type=type_, manifest=sha(manifest))
    out = ctx.ws(bid, "approvals", f"{aid}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"manifest": json.loads(manifest), "payload": payload}, indent=2), encoding="utf-8")
    return aid


def sweep(ctx, bid: str) -> int:
    """An expired approval can never run, so it must not sit in the queue or block a fresh one."""
    old = [r["id"] for r in ctx.db.execute("SELECT id,manifest FROM actions WHERE business_id=? AND status IN ('pending','approved')", (bid,))
           if parse_time(json.loads(r["manifest"])["expires_at"]) <= now()]
    for aid in old:
        with tx(ctx.db) as c:
            r = c.execute("SELECT * FROM actions WHERE id=?", (aid,)).fetchone()
            if c.execute("UPDATE actions SET status='expired', signature=NULL, updated_at=? WHERE id=? AND status IN ('pending','approved')",
                         (iso(), aid)).rowcount:
                _follow(c, r, "canceled")
                audit.log(c, "system", "action.expire", bid, id=aid)
    return len(old)


def get(ctx, bid: str, aid: str):
    r = ctx.db.execute("SELECT * FROM actions WHERE id=? AND business_id=?", (aid, bid)).fetchone()
    if not r:
        raise MosError(f"no action {aid} in {bid}")
    return r


def _follow(c, r, state: str):
    """Carry the linked task along with its action."""
    if r["task_id"]:
        c.execute("UPDATE tasks SET state=?, updated_at=? WHERE business_id=? AND id=?", (state, iso(), r["business_id"], r["task_id"]))


def record_approval(ctx, bid: str, aid: str, signature: str):
    """Accepts a signature; grants nothing by itself, because execute() re-verifies it."""
    r = get(ctx, bid, aid)
    if r["status"] != "pending":
        raise MosError(f"{aid} is {r['status']}, not pending")
    if not signature_valid(ctx, r["manifest"].encode(), signature):
        raise MosError("signature is not from the pinned owner key over this exact manifest")
    m = json.loads(r["manifest"])
    if parse_time(m["expires_at"]) <= now():
        raise MosError(f"{aid} expired at {m['expires_at']}")
    with tx(ctx.db) as c:
        n = c.execute("UPDATE actions SET status='approved', signature=?, approved_at=?, updated_at=? WHERE id=? AND status='pending'",
                      (signature, iso(), iso(), aid)).rowcount
        if not n:
            raise MosError(f"{aid} changed while being approved")
        _follow(c, r, "approved")
        audit.log(c, "owner", "action.approve", bid, id=aid)


def reject(ctx, bid: str, aid: str, reason: str):
    r = get(ctx, bid, aid)
    with tx(ctx.db) as c:
        n = c.execute("UPDATE actions SET status='rejected', signature=NULL, updated_at=? WHERE id=? AND status IN ('pending','approved')",
                      (iso(), aid)).rowcount
        if not n:
            raise MosError(f"{aid} is past the point of rejection")
        _follow(c, r, "rejected")
        audit.log(c, "operator", "action.reject", bid, id=aid, reason=reason)


def preflight(ctx, bid: str, r) -> dict:
    """Every reason to refuse, checked against current state rather than staged state."""
    from . import outreach, workspace
    m, payload = json.loads(r["manifest"]), json.loads(r["payload"])
    if r["status"] != "approved":
        raise MosError(f"{r['id']} is {r['status']}; only an approved action can execute")
    if not signature_valid(ctx, r["manifest"].encode(), r["signature"]):
        raise MosError("owner signature invalid")
    if (m["business_id"], m["action_id"], m["type"]) != (bid, r["id"], r["type"]):
        raise MosError("manifest does not belong to this business and action")
    if m["staged_by"] == PRINCIPAL:
        raise MosError("self-approval: stager and approver are the same actor")
    if parse_time(m["expires_at"]) <= now():
        raise MosError(f"approval expired at {m['expires_at']}")
    if m["scheduled_at"] and parse_time(m["scheduled_at"]) > now():
        raise MosError(f"not due until {m['scheduled_at']}")
    if m["policy_hash"] != policy_hash(ctx):
        raise MosError("policy changed since approval")
    if sha(canonical({"type": m["type"], "account_id": m["account_id"], "payload": payload, "scheduled_at": m["scheduled_at"]})) != m["payload_hash"]:
        raise MosError("payload does not match the approved hash")
    for name, h in m["asset_hashes"].items():
        p = ctx.ws(bid, name)
        if not p.is_file() or sha_file(p) != h:
            raise MosError(f"asset changed since approval: {name}")
    if r["type"] != "policy.resume":
        kill.check(ctx, bid)
    if r["type"] not in LOCAL_TYPES:
        workspace.require_approved_profile(ctx, bid)
        adapters.check_account(ctx, bid, r["type"], m["account_id"])
    if r["type"] == "outreach.email":
        outreach.check(ctx, bid, payload)
    cost = budget.micro(m["max_cost_usd"])
    if cost:
        c = ctx.db.execute("SELECT * FROM costs WHERE id=? AND business_id=? AND status='reserved'", (m["reservation"], bid)).fetchone()
        if not c or c["reserved_micro"] < cost:
            raise MosError("no open budget reservation covers this action")
    return m


HANDOFF = {"buffer.draft"}  # an approved action that Claude's own connector carries out


def handoff_call(account: str, payload: dict) -> dict:
    """The only arguments the guard lets through."""
    meta = {"facebook": {"facebook": {"type": "post"}}}.get(payload["platform"])
    return {"channelId": account, "schedulingType": "automatic", "text": payload["text"], "saveToDraft": True, **({"metadata": meta} if meta else {})}


def handed_over(ctx, bid: str, aid: str, post_id: str = "", refused: str = "") -> dict:
    """What Buffer answered. Without a post id or a plain refusal, nobody knows, and it is never tried again."""
    r = get(ctx, bid, aid)
    if r["type"] not in HANDOFF or r["status"] != "executing":
        raise MosError(f"{aid} is {r['status']}; only a post that was just handed over can be closed")
    if post_id and refused:
        raise MosError("give the post id or the refusal, not both")
    if post_id and not re.fullmatch(r"[0-9a-f]{24}", post_id):
        raise MosError("a Buffer post id is 24 characters, 0-9 and a-f")
    status, note = ("verified", {"receipt_id": f"buffer:{post_id}"}) if post_id else ("failed", {"error": refused}) if refused.strip() else ("unknown_outcome", {"error": "no clear answer from Buffer"})
    with tx(ctx.db) as c:
        c.execute("UPDATE actions SET status=?, receipt=?, updated_at=? WHERE id=? AND status='executing'", (status, canonical(note).decode(), iso(), aid))
        _follow(c, r, status)
        audit.log(c, "executor", f"action.{status}", bid, id=aid, receipt=note)
    return {"action": aid, "status": status, "receipt": note}


def execute(ctx, bid: str, aid: str) -> dict:
    if get(ctx, bid, aid)["type"] in HANDOFF:
        from . import guard
        if not guard.standing(ctx):
            raise MosError("first call Buffer's list_channels, so the guard shows it is watching. If this still appears, the guard is not running here: post by hand from the kit")
    from . import outreach
    r = get(ctx, bid, aid)
    m = preflight(ctx, bid, r)
    with tx(ctx.db) as c:  # claim: exactly one process can move approved -> executing
        if r["type"] != "policy.resume":
            kill.check(ctx, bid)
        if r["type"] == "outreach.email":  # an opt-out can land between preflight and claim
            outreach.check(ctx, bid, json.loads(r["payload"]))
        n = c.execute("UPDATE actions SET status='executing', updated_at=? WHERE id=? AND status='approved' AND signature=?",
                      (iso(), aid, r["signature"])).rowcount
        if not n:
            raise MosError(f"{aid} was claimed or changed by another process")
        _follow(c, r, "executing")
        audit.log(c, "executor", "action.claim", bid, id=aid)
    payload = json.loads(r["payload"])
    if r["type"] in HANDOFF:
        return {"action": aid, "status": "executing", "call": {"tool": "create_post", "arguments": handoff_call(m["account_id"], payload)},
                "next": "call Buffer's create_post once with exactly these arguments, then run `handed-over` with the post id it returns"}
    try:
        receipt = _local(ctx, bid, r["type"], payload) if r["type"] in LOCAL_TYPES else \
            adapters.for_type(ctx, r["type"]).execute_approved(aid, m["account_id"], payload)
        if not receipt.get("receipt_id"):
            raise RuntimeError("adapter returned no receipt")
        status, note = "verified", receipt
        if r["type"] not in LOCAL_TYPES and not adapters.for_type(ctx, r["type"]).verify(receipt["receipt_id"]):
            status = "unknown_outcome"
    except adapters.DefiniteFailure as e:
        status, note = "failed", {"error": str(e)}
    except Exception as e:  # sent or not? Nobody knows, so it is never retried automatically.
        status, note = "unknown_outcome", {"error": f"{type(e).__name__}: {e}"}
    with tx(ctx.db) as c:
        c.execute("UPDATE actions SET status=?, receipt=?, updated_at=? WHERE id=?", (status, canonical(note).decode(), iso(), aid))
        _follow(c, r, status)
        if r["type"] == "outreach.email" and status != "failed":  # an unknown outcome counts as sent, so no follow-up doubles it
            outreach.record(ctx, bid, payload["domain"], "sent", aid, c)
        audit.log(c, "executor", f"action.{status}", bid, id=aid, receipt=note)
    return {"action": aid, "status": status, "receipt": note}


def _local(ctx, bid: str, type_: str, payload: dict) -> dict:
    from . import workspace
    if type_ == "profile.approve":
        current = workspace.profile_hash(ctx, bid)
        if current != payload["profile_hash"]:
            raise adapters.DefiniteFailure("profile changed since it was staged; stage it again")
        with tx(ctx.db) as c:
            c.execute("UPDATE businesses SET profile_status='approved', profile_hash=? WHERE id=?", (current, bid))
        return {"receipt_id": f"local:{current}"}
    if type_ == "asset.approve":
        from . import creative
        return {"receipt_id": creative.mark_approved(ctx, bid, payload["campaign"], payload["files"])}
    scope = payload["scope"]
    if scope not in ("global", bid):
        raise adapters.DefiniteFailure("resume scope must be this business or global")
    with tx(ctx.db) as c:
        c.execute("DELETE FROM kill WHERE scope=?", (scope,))
        audit.log(c, "owner", "kill.resume", bid, scope=scope)
    return {"receipt_id": f"local:resume:{scope}"}
