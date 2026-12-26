# Connecting real numbers and Buffer

Offer a connection when a request would be better for it, once, in one line. Everything works without any of them. The owner signs in themselves;
never ask for a key, a code or a password, and never paste one into a command.

## Google Analytics (Google's own connector, still marked experimental)
1. In a Google Cloud project, the owner turns on the Google Analytics Admin API and the Google Analytics Data API, then signs in with
   `gcloud auth application-default login` and only the `analytics.readonly` scope. Google's page has the current steps:
   https://developers.google.com/analytics/devguides/MCP. It takes a while the first time. A CSV export gives the same report without it.
2. `claude mcp add analytics -- pipx run analytics-mcp`, without `--allow-write`.
3. Put `"ga4:<property id>"` in the project's `allowed_accounts`. Call `run_report` for that property only, save the answer exactly as it came to a
   .json file, and `metrics-import <id> <file> --source ga4 --property <property id> --start ... --end ... --note "sessions by source"`.

Worth asking each week: sessions and key events by `sessionSource`; key events by `landingPagePlusQueryString`. Our links carry utm tags, so a
campaign shows up under `sessionCampaignName`.

## Search Console
There is no connector by Google. Use an export (Performance, then Export). If the owner already has a connector they trust, save its raw answer
as .json and import it with `--source gsc`. Do not recommend a third-party one: it would get access to their Google account.

## Buffer: signed posts, saved as drafts
Buffer's official connector: `claude mcp add --transport http buffer https://mcp.buffer.com/mcp`, then `/mcp` to sign in. Buffer decides what its free plan allows.

A guard hook stands in front of it. It lets reads through, and one write: `create_post` with `saveToDraft: true`, with the exact text and channel
the owner signed, once. Publishing, scheduling, editing and deleting stay with the owner, in Buffer.
1. Call `list_channels`. That gives the channel ids and shows the guard is awake.
2. Once per channel: add `"buffer:<channel id>"` to `allowed_accounts`, then `account-add <id> buffer <channel id> write`. The profile then needs a
   signature again, because the accounts are part of it.
3. `posts-stage <id> <campaign> --channel linkedin=<channel id> --channel x=<channel id>`. Tell the owner what is waiting, and stop.
4. After they sign: `execute <id> <action>` returns `call`. Make that one call with exactly those arguments.
5. `handed-over <id> <action> --post-id <the id Buffer returned>`, or `--refused "<Buffer's words>"`. With neither, the outcome is recorded as unknown
   and nothing is tried again: the owner looks in Buffer.
6. Tell the owner the drafts are in Buffer and that they press publish. After it is live, log it with `posted`.

"The guard is not running here" means just that: use `posts-kit` and let the owner post by hand. Do not call Buffer another way.
Posts with pictures, and videos, go up by hand from the kit.

Results: `get_aggregated_post_metrics` and `list_posts` can fill in `post-result`. Copy only numbers they show.
