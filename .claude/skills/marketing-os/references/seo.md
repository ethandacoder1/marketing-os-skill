# SEO, GEO and AEO

**Site audit:** `seo-audit <id> [--max 60]` (at most 300 pages; about 2 s each). It reads robots.txt and the sitemap, crawls the project's own public pages,
opens six of them as a phone, writes `reports/seo-<date>.md` and compares with last time. It never signs in and its visits send no analytics writes.
If the module is off and the owner asked for this: `module <id> seo on`.

1. Read the report and its raw file before saying anything. "Nothing found" means these checks found nothing, not that the site is perfect.
   Check one finding of each kind by hand before calling it a problem.
2. `whole_site: false` means a sample. Say so, and raise `--max` if the owner wants everything.
3. Add search data: Search Console export, then `metrics-import` (analytics.md). It is not a full ranking database: rows are missing by design.
4. Per finding, give: affected URLs, evidence ID, severity, expected impact as a hypothesis, effort, exact fix, how to test it, how to undo it.
5. Fixes go on a branch in the website's repo with its own rules, as a pull request. Deploying is the owner's step. Run the audit again afterwards.

Not covered by the crawler: international tags, local listings, link profiles, server logs, Google's field speed data. Say so when it matters.
The Google Indexing API is for eligible types only. Programmatic pages must each hold unique useful data. No ranking promises.

**GEO/AEO:** fix a prompt set. For each run log provider, model, date, locale, web grounding on or off, mention, citations, competitors.
Samples vary; never report a universal AI rank. `llms.txt` and keyword repetition are not proven mechanisms.

Links are earned: no paid schemes, no spam.
