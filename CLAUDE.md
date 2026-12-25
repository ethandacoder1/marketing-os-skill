# Project rules for marketing-os
- Project constraints only. Marketing facts live in `workspaces/<id>/`.
- Run the core as `python -m mos`; tests as `python tools/check.py` (the whole suite, in parallel).
- Standard library only. A new dependency needs an audit entry in docs/AUDIT.md first.
- `vendor/` is pinned, read-only knowledge. Never run its scripts and never hand-edit it.
- Never weaken a check in `mos/` to make a run or a test pass. `approve` and `owner-init` belong to the owner; never run them.
- No feature is done until its acceptance test passes. Ideas for later stay in docs/ROADMAP.md.
