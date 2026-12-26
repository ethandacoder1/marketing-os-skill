"""A hook that stands between Claude and a connected Buffer account. It lets reading through, and one kind of write: saving, as a draft,
the exact text the owner signed, on the exact channel, once. Everything it cannot read or does not recognise is refused."""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import timedelta

from . import approvals, kill
from .core import Ctx, iso, now, parse_time

READS = {"get_account", "list_channels", "get_channel", "list_posts", "get_post", "get_aggregated_post_metrics", "list_ideas", "list_idea_groups", "list_assets",
         "list_post_templates", "get_post_template"}
ALLOWED = {"channelId", "schedulingType", "text", "saveToDraft", "metadata"}
MINUTES = 30
SEEN = "guard_seen"


def reason(ctx, tool: str, given: dict) -> str | None:
    """Why this call must not run, or None."""
    if not tool.startswith("mcp__"):
        return None
    server, _, name = tool[5:].rpartition("__")
    name = name.replace("-", "_").lower()
    ours = "buffer" in tool.lower() or name == "list_channels" or (name in ("create_post", "edit_post", "delete_post") and ({"channelId", "postId"} & set(given)))
    if not ours:
        return None
    ctx.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (SEEN, iso()))
    if name in READS:
        return None
    if name != "create_post":
        return f"Marketing OS never uses {name} in Buffer. The owner does that in Buffer itself."
    if given.get("saveToDraft") is not True:
        return "Only drafts: saveToDraft must be true. The owner presses publish in Buffer."
    extra = set(given) - ALLOWED
    if extra:
        return f"The owner did not sign {', '.join(sorted(extra))}. Send only what `execute` returned."
    for r in ctx.db.execute("SELECT * FROM actions WHERE type='buffer.draft' AND status='executing'").fetchall():
        p, a = json.loads(r["payload"]), json.loads(r["manifest"])
        if (given.get("text"), given.get("channelId")) != (p["text"], a["account_id"]) or given != approvals.handoff_call(a["account_id"], p):
            continue
        if not approvals.signature_valid(ctx, r["manifest"].encode(), r["signature"]):
            return "The owner's signature on this post is not valid."
        kill.check(ctx, r["business_id"])
        if now() - parse_time(r["updated_at"]) > timedelta(minutes=MINUTES):
            return "This hand-over is too old. Ask the owner to look in Buffer before anything else."
        try:
            ctx.db.execute("INSERT INTO meta VALUES(?,?)", (f"handed:{r['id']}", iso()))
        except sqlite3.IntegrityError:
            return "This post was already sent to Buffer once. It is never sent twice; look in Buffer."
        return None
    return "The owner has not signed this exact text for this channel. Stage it, and wait for the signature."


def standing(ctx) -> bool:
    """Has the hook looked at a Buffer call in the last few minutes? A hook that never starts stops nothing, so a hand-over waits for proof that it does."""
    r = ctx.db.execute("SELECT value FROM meta WHERE key=?", (SEEN,)).fetchone()
    return bool(r) and now() - parse_time(r["value"]) < timedelta(minutes=MINUTES)


def main() -> int:
    try:
        d = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        ctx = Ctx()
        try:
            why = reason(ctx, d["tool_name"], d.get("tool_input") or {})
        finally:
            ctx.close()
    except Exception as e:  # fail closed
        why = f"Marketing OS could not check this call: {e}"
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": why}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
