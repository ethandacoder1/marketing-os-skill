# Contributing

Bug reports, fixes and new ideas are welcome. For anything big, open an issue first.

1. Fork, then branch from `main`.
2. Run `python tools/check.py`. It needs only Python 3.11 or newer; the video tests run too if you have done `python tools/install.py --video`.
3. Open a pull request that says what changed and how you checked it.

House rules:
- Python's standard library only. A new dependency needs a row in [docs/AUDIT.md](docs/AUDIT.md) first.
- Never loosen a check in `mos/` to make something pass.
- A new control needs a test, and a line in `tools/mutate.py` that switches it off and expects a test to fail.
- Never tune a rule on `evals/false-claims-unseen.txt`. It is there to tell the truth about the check.
- After editing `config/routing.json` or the rules in `mos/claims.py`, run `python tools/site.py`; after `launcher/SKILL.md`, `python tools/plugin.py`.
- Leave `vendor/` alone. It is other people's work, pinned by hash.
- Never commit anything from `workspaces/` or `runtime/`. Git ignores both, and a test checks.
