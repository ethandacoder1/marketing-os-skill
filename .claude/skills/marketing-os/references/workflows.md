# Workflows

## Task states
`queued -> researching -> drafting -> QA -> awaiting_approval -> approved -> executing -> verified`

Also `rejected`, `blocked`, `failed`, `canceled`, `unknown_outcome`. `task-advance` cannot reach approved or executing: only the
owner's signature and the executor move work there. Local-only work ends at `verified` after QA.

## New project
Find out for yourself; the owner should not have to explain their own product.
1. `sources "<name>" "<website or other name>"` lists the code folders and Claude memory notes on this computer that mention it. Read those: README,
   CLAUDE.md, pricing and feature code, recent commits (`git log -15`), and each note. Look at the folder this chat is in. If the app can search past
   chats, search the name there. No local code: `gh repo list`. Read only what matches this project.
2. `onboard <id> <website>`: a short lowercase id from the name. No website yet: `onboard <id> --about "<one true sentence>"`.
   A wrong or offline address is refused; find the right one in the repo.
3. Save what you learned as evidence with the file and commit as its source, then fill `context.md` from it. The live product outranks code, code
   outranks a README, and all of them outrank an old note: a feature in the repo may not be live. When two disagree, check the live one.
4. When there is a code repo, write `product.toml` (`repo`, `ref`, `facts_ref`, `prices`, `watch`) so `drift` notices changes later. `prices` alone is fine.
   In `business.toml`: `local_app` for a demo copy running here, `link_domains` for an app store or booking page, `platforms` to choose among tiktok,
   instagram, youtube, linkedin, x, facebook, threads, bluesky and google-business, `login_path` if sign-in is not on the home page.
5. If you came across things the owner wrote (posts, emails, an about page), `voice-learn` them.
6. Go on with the request. Do the rest of the profile below only when the owner wants strategy, daily runs or automation.

## Completing the profile
1. Read `context.md` and the evidence it cites.
2. If a page is flagged client-rendered, open it in a browser, save the visible text to a file, then
   `evidence-add <id> page <url> <file> --quality observed`.
3. Fill a `## ` section only from cited evidence (`[observed] ... (ev:ID)`) or the owner's words (`[owner]`). Guesses are `[hypothesis]`.
   Leave the word `MISSING` in any section the owner has not confirmed: that is what keeps it on the missing list.
   An observed heading is not a product fact: it can be a roadmap item, an example or old copy. Read the snapshot around it before
   writing a capability, and never market something listed as planned.
4. Ask the owner, in one message, only for what no source could answer. Ask for facts, never credentials.
5. The owner picks one objective, one or two channels and a workspace budget in `business.toml`.
6. `stage-profile <id>`. The owner runs `approve`; then run `execute`. Any later edit to the profile or price file re-opens approval.

## Daily
1. Read the report. Its binding constraint comes first; do not propose traffic while conversion or measurement is blocked.
2. Choose ONE action. `route` it, `task-new`, draft into the workspace, attach the handoff.
3. `task-advance` to researching, drafting, QA; run `qa`; then `verified` (local) or `stage` and `awaiting_approval` (external).
4. If the evidence is not there, advance to `blocked` and say exactly what is needed.

## Handoff JSON (all keys required)
business_id, task_id, campaign_id, skill_version, status, inputs, evidence_refs, assumptions, artifact_paths, estimated_cost,
actual_cost, risks, approval_required, next_action. Write it to a file and pass `@path`.

## Anything else (`general`)
Work out what a good result looks like, use whichever tool or skill makes it, and keep the same rules: evidence for claims, drafts in the project's
folder, `qa` on anything public, `stage` for anything that leaves this machine.

## Choosing work
Rank by impact x confidence / effort, argued in words without false precision. Prefer what can be tested and reversed.
One primary and at most three supporting skills per task. Delegate to `mos-researcher` only when reading would flood this session.
