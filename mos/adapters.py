"""Adapter contract: capabilities, read, stage, execute_approved, verify, health.

Only the mock write adapter is registered. Buffer builds and interprets requests but has no transport, so nothing here can reach an
external write API."""
from __future__ import annotations

import json

from .core import MosError, canonical, iso, parse_time


class DefiniteFailure(Exception):
    """The provider certainly did nothing. Any other exception means 'unknown outcome'."""


class MockSocial:
    provider = "mock"
    capabilities = {"social.publish", "outreach.email"}

    def __init__(self, ctx):
        self.outbox = ctx.data / "runtime" / "mock_outbox.jsonl"

    def _sent(self) -> list[dict]:
        return [json.loads(x) for x in self.outbox.read_text(encoding="utf-8").splitlines()] if self.outbox.exists() else []

    def health(self) -> str:
        return "mock"

    def execute_approved(self, key: str, account: str, payload: dict) -> dict:
        mode = payload.get("simulate")
        if mode == "reject":
            raise DefiniteFailure("mock provider rejected the request")
        if not any(x["key"] == key for x in self._sent()):
            with open(self.outbox, "a", encoding="utf-8", newline="\n") as f:
                f.write(canonical({"key": key, "account": account, "payload": payload, "at": iso()}).decode() + "\n")
        if mode == "timeout":  # delivered, but the caller never hears back
            raise TimeoutError("mock provider timed out")
        return {"receipt_id": f"mock:{key}"}

    def verify(self, receipt_id: str) -> bool:
        return any(f"mock:{x['key']}" == receipt_id for x in self._sent())


class Buffer:
    """Buffer's GraphQL createPost, tested against a fake transport. Not registered in ADAPTERS: see SECURITY.md.

    Buffer documents no idempotency key, so a lost reply is an unknown outcome and is never retried. Posts are created as drafts in
    Buffer unless the approved payload says otherwise, which leaves the owner a last look there."""
    provider = "buffer"
    capabilities = {"buffer.post"}
    transport = None  # callable(request: dict) -> dict; only tests set it
    REFUSED = {"InvalidInputError", "UnauthorizedError", "LimitReachedError", "NotFoundError"}  # validation: Buffer did nothing

    def __init__(self, ctx):
        self.ctx = ctx

    def health(self) -> str:
        return "not connected" if self.transport is None else "test transport"

    @staticmethod
    def request(key: str, account: str, p: dict) -> dict:
        if set(p) - {"text", "platform", "video_url", "due_at", "ai_generated", "draft", "title", "category_id"} or not str(p.get("text", "")).strip():
            raise MosError("a Buffer post has text, platform, and optionally video_url, due_at, ai_generated, draft, title, category_id")
        ai = bool(p.get("ai_generated"))
        meta = {"instagram": {"type": "reel", "shouldShareToFeed": True, "isAiGenerated": ai}, "tiktok": {"isAiGenerated": ai, "isBrandOrganic": True},
                "youtube": {"title": p.get("title"), "categoryId": p.get("category_id"), "isAiGenerated": ai, "madeForKids": False}}
        if p.get("platform") not in meta:
            raise MosError(f"platform must be one of {', '.join(meta)}")
        if p["platform"] == "youtube" and not (p.get("title") and p.get("category_id")):
            raise MosError("YouTube needs title and category_id")
        if p.get("due_at"):
            parse_time(p["due_at"])
        inp = {"channelId": account, "text": p["text"], "schedulingType": "automatic", "mode": "customScheduled" if p.get("due_at") else "addToQueue",
               "saveToDraft": p.get("draft", True) is not False, "source": f"marketing-os:{key}",
               "assets": [{"video": {"url": p["video_url"]}}] if p.get("video_url") else [], "metadata": {p["platform"]: meta[p["platform"]]}}
        if p.get("due_at"):
            inp["dueAt"] = p["due_at"]
        return {"query": "mutation($input: CreatePostInput!) { createPost(input: $input) { __typename ... on PostActionSuccess { post { id status } } "
                         "... on MutationError { message } } }", "variables": {"input": inp}}

    def execute_approved(self, key: str, account: str, payload: dict) -> dict:
        if self.transport is None:
            raise DefiniteFailure("Buffer is not connected; use the manual posting package")
        try:
            req = self.request(key, account, payload)
        except MosError as e:
            raise DefiniteFailure(str(e)) from None
        r = (self.transport(req).get("data") or {}).get("createPost") or {}
        if r.get("__typename") in self.REFUSED:
            raise DefiniteFailure(f"Buffer refused: {r['__typename']}: {r.get('message', '')}")
        if r.get("__typename") != "PostActionSuccess" or not (r.get("post") or {}).get("id"):
            raise RuntimeError(f"Buffer gave no clear answer: {r.get('__typename')}")
        return {"receipt_id": r["post"]["id"]}

    def verify(self, receipt_id: str) -> bool:
        r = self.transport({"query": "query($input: PostInput!) { post(input: $input) { id status } }", "variables": {"input": {"id": receipt_id}}})
        p = (r.get("data") or {}).get("post") or {}
        return p.get("id") == receipt_id and p.get("status") not in (None, "error")


class BufferDraft:
    """Nothing here talks to Buffer. An approved draft is handed to Claude, whose own Buffer connection saves it; mos/guard.py checks that call."""
    provider = "buffer"
    capabilities = {"buffer.draft"}

    def __init__(self, ctx):
        pass

    def health(self) -> str:
        return "handed over, never sent from here"


ADAPTERS = [MockSocial, BufferDraft]

# What each source is today, and what to do without it. Nothing is claimed as connected.
INVENTORY = [
    ("google-search-console", "read", "Your own connector, Chrome read or CSV export"), ("ga4", "read", "Google's Analytics connector, Chrome read or CSV export"),
    ("posthog", "read", "Chrome read or CSV export"), ("bing-webmaster", "read", "Chrome read or CSV export"),
    ("pagespeed", "read", "Local Lighthouse"), ("buffer", "write", "Signed drafts through your own Buffer connector, or the manual kit"),
    ("postiz", "write", "Not adopted (AGPL, hosting)"), ("github", "write", "Local branch and diff"),
    ("tiktok/meta/youtube/linkedin", "write", "Manual posting package; native export"),
    ("reddit", "read", "Authorized sources only"), ("email/crm", "write", "Draft for manual send"),
    ("gemini/anthropic-api", "paid", "Claude Code session"), ("telegram", "write", "Local inbox"),
]


def for_type(ctx, type_: str):
    for a in ADAPTERS:
        if type_ in a.capabilities:
            return a(ctx)
    raise MosError(f"no adapter can perform {type_}; produce a manual package instead")


def check_account(ctx, bid: str, type_: str, account_id: str):
    adapter = for_type(ctx, type_)
    ref = f"{adapter.provider}:{account_id}"
    if ref not in ctx.business_config(bid).get("allowed_accounts", []):
        raise MosError(f"account {ref} is not in allowed_accounts for {bid}")
    row = ctx.db.execute("SELECT * FROM accounts WHERE provider=? AND account_id=?", (adapter.provider, account_id)).fetchone()
    if not row or row["business_id"] != bid:
        raise MosError(f"account {ref} is not registered to {bid}")
    if row["scope"] != "write":
        raise MosError(f"account {ref} is read-only")


def add_account(ctx, bid: str, provider: str, account_id: str, scope: str, secret_ref: str | None = None):
    from . import audit
    from .core import SECRET
    ctx.require_business(bid)
    if secret_ref and (SECRET.search(secret_ref) or not secret_ref.startswith(("env:", "keyring:"))):
        raise MosError("secret_ref must be a reference such as env:BUFFER_TOKEN, never the secret itself")
    row = ctx.db.execute("SELECT business_id FROM accounts WHERE provider=? AND account_id=?", (provider, account_id)).fetchone()
    if row:
        raise MosError(f"{provider}:{account_id} is already registered to {row['business_id']}")
    ctx.db.execute("INSERT INTO accounts VALUES(?,?,?,?,?,'manual')", (bid, provider, account_id, scope, secret_ref))
    audit.log(ctx.db, "agent", "account.add", bid, provider=provider, account=account_id, scope=scope)
