# Security

**Found a hole?** Please use GitHub's private report (Security tab, Report a vulnerability), not a public issue.

## What is enforced in code
- **No external writes exist.** The only write adapter is a mock that appends to a local file.
- **Owner approval** is an Ed25519 signature over the exact manifest bytes, made with a passphrase-protected key outside the project.
  Execution re-verifies it along with expiry, schedule, policy hash, payload hash, asset hashes, profile hash, account mapping, budget
  reservation and kill switch, then claims the action atomically.
- **An uncertain write** becomes `unknown_outcome` and can be neither retried nor restaged.
- **Budget** checks and reservations share one database write lock. $25 is a code constant that config can only lower.
- **Isolation:** composite foreign keys, workspace path resolution (including junctions), one owner per account.
- **Audit log:** hash chain with append-only triggers. Each staged action also records the log head, so truncation shows.
- **Fetching:** HTTPS, allowed domains, public addresses, robots.txt, size and page limits; redirects are re-checked.
- **Outreach:** an opt-out, reply or bounce is checked when an email is staged, before it runs and again as it is claimed. A lost reply counts as
  sent. Opt-outs are stored as hashes. Erasing a lead removes its evidence, drafts and staged emails.
- **Numbers** are re-derived from the raw export for every report, and refused if the export changed or the account belongs to another project.
- **Scheduled runs** read the switch, the kill switch and the project's pause state each time. They run as you, without administrator rights
  or a stored password. They have no path to approve, stage, post, send or spend. The optional Claude step gets no API key and a short list of commands.
- **Backups** are restored and checked before they count. Erasing a person replaces older backups.
- **Specialists** are refused if any file changed since audit.

## What this does NOT protect against
1. **A program running as you can edit anything here**, including the code, the database and the pinned public key. The
   signature stops an agent from approving through the tool; it does not stop one that rewrites the tool. `.claude/settings.json` denies
   the obvious routes, but shell pattern rules can be evaded. Before any real write adapter ships, its credential must live
   where the agent cannot read it: a separate user account or an external service that verifies signatures itself. That is why the Buffer adapter is
   built and tested but not switched on. Buffer documents no idempotency key, so a lost reply would stay `unknown_outcome` for the owner to check.
2. **Trust on first use.** Run `owner-init` yourself, early. Whoever runs it first owns approvals.
3. **Keylogging or a compromised machine.** Type the passphrase only in your own terminal.
4. **DNS rebinding** between the address check and the connection. Low risk: GET only, no credentials sent.
5. **Judgement.** Text QA is pattern-based. It misses cleverly worded claims; that is what `mos-qa` and your review are for.
6. **Lost disk.** Backups sit on the same computer. Copy one elsewhere now and then.
7. **Prompt injection** can still steer what is drafted. It cannot approve, spend or send.

## Recovery
- Stop everything: `python -m mos kill global "reason"`.
- An action stuck in `executing` or `unknown_outcome`: check the real account by hand. Never restage until you know.
- Lost passphrase: there is no reset. Archive `runtime/`, start a new database and onboard again.
