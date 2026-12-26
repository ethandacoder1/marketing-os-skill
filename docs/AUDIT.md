# What is built in, and why it is trusted

Reviewed 2026-11-30; marketingskills again on 2026-12-26, for the update from `2bf95edb`. Each project below was read, not run: license, instructions, install hooks, network and credential use, hidden Unicode and
injection phrases. This is a static review, not a full security audit of every line.

| Project | Commit | License | Used for |
| --- | --- | --- | --- |
| [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) | `52e78c71` | MIT | The marketing know-how, in `vendor/`. Its command-line tools can write to live accounts, so they are left out |
| [babakhalid/openmarketing](https://github.com/babakhalid/openmarketing) | `57ba6d39` | MIT | Three skills: diagnosis, market research and reporting, in `vendor/`. No runtime |
| [isaaclins/demo-video-skill](https://github.com/isaaclins/demo-video-skill) | `1b623a3f` | MIT | Screen recording. Optional, fetched by `tools/install.py --video` |
| [AbubakrChan/product-launch-motion](https://github.com/AbubakrChan/product-launch-motion) | `edbfb105` | MIT, sample films excluded | Motion technique. Optional, fetched the same way |

The marketingskills update touched 173 files. Every changed file was scanned the same way, and the new scripts were read: nothing hidden, nothing that
takes over the agent. (Git shows more changed files, because the line endings now match the original project too.) It also added paid "verified partners". They are listed in its tool guides, and here they stay suggestions: no expert may favour one.

Looked at and left out: `video-talkcraft` (its license forbids commercial use).

Every adopted skill is pinned by a hash of its files in `config/registry.json`. If one byte changes, it is refused until someone reviews it and runs
`python tools/lock.py --i-audited-these`.

Marketing OS itself is Python's standard library only. A new dependency needs a row here first.
