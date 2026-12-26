# Analytics and reporting

**Getting numbers in** (read-only; the access ladder is in integrations.md):
- An export: `metrics-import <id> <file.csv> --source gsc --property <property> --start 2026-12-01 --end 2026-12-07 --note "Performance > Queries, web, all countries"`
- Google Analytics through its connector, or a Search Console answer as .json: connections.md. The raw answer imports as it is.
- A page read in the owner's browser: write exactly what it showed to a JSON file such as `{"signups": 31, "visitors": 535}` and import it the same way.
  Leave out anything the page did not show. Use one note text per report, word for word, so periods can be compared.
- The property must be in the project's `allowed_accounts` (`"<source>:<property>"` or `"browser:<property>"`). Another project's account is refused.

`metrics-report <id>` re-reads the raw file every time and refuses if a number no longer matches it. It compares only periods of equal length.
`stale` means out of date: refresh it before drawing on it. Never read a personal record when a total answers the question.

**Campaigns:** `campaign-new <id> <name> "<objective>" "<the one number>"`, then `campaigns <id>`.

**Weekly report:** `run <id> weekly` writes what changed, what worked, what did not, tests and what waits for the owner, without Claude. When the owner
asks for a report, run it, then add judgement in your reply: what it means, and one or two tests next with decision rules.

Views and reach mean different things per platform; do not add them. Cost per qualified lead is undefined at zero leads. CAC discloses its
allocation. Attributed revenue names its rule. Views are not revenue. `report all`: run per project and keep each section separate.
