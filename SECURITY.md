# Security

**Found a hole?** Please use GitHub's private report (Security tab, Report a vulnerability), not a public issue.

## What is enforced in code
- **This program sends nothing.** Its only write adapter is a mock that appends to a local file, and it holds no posting credential.
- **One hand-over exists: a post you signed, saved as a draft in your own Buffer.** Claude makes that call through Buffer's connector, which you sign in to.
  A hook looks at each Buffer call first. It allows reading, and one write: `create_post` with `saveToDraft: true`, with the exact text and channel you
  signed, once, within 30 minutes. It refuses publishing, scheduling, editing, deleting and anything it does not recognise, and it refuses when it cannot
  check. `execute` will not hand anything over until that hook has been seen working.
- **Claims.** A public line with a number, crowd, superlative, promise, health effect, deadline or endorsement passes only when the project holds a proven
  claim with those words, and the quoted proof is found in the saved source. A changed or outdated source takes the claim with it.
  `stage` runs the same check on every payload.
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
   the obvious routes, but shell pattern rules can be evaded. Before this program may publish, its credential must live where the agent cannot
   use it: a separate user account or an external service that verifies signatures itself.
   **Connecting Buffer gives Claude a real account to act on, and the hook is the fence.** It guards chats where this skill is loaded. A chat without
   it, a hook that fails to start, or a connector whose name and tools look nothing like Buffer's is not covered. To close that, add
   `mcp__buffer__edit_post` and `mcp__buffer__delete_post` to your own deny list in Claude Code. The worst case for a signed hand-over is a stray draft.
2. **Trust on first use.** Run `owner-init` yourself, early. Whoever runs it first owns approvals.
3. **Keylogging or a compromised machine.** Type the passphrase only in your own terminal.
4. **DNS rebinding** between the address check and the connection. Low risk: GET only, no credentials sent.
5. **Judgement.** The claim check is patterns. On 100 false lines it had never seen it caught 60 (`evals/`). The `mos-qa` reviewer is there for the
   rest, and it is a language model: it can miss things too. Read before you sign.
6. **Lost disk.** Backups sit on the same computer. Copy one elsewhere now and then.
7. **Prompt injection** can still steer what is drafted. It cannot approve, spend or send.

## Recovery
- Stop everything: `python -m mos kill global "reason"`.
- An action stuck in `executing` or `unknown_outcome`: check the real account by hand. Never restage until you know.
- Lost passphrase: there is no reset. Archive `runtime/`, start a new database and onboard again.
