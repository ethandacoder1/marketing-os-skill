<p align="center"><a href="https://marketingosskill.netlify.app/"><img src="docs/assets/social.png" alt="Marketing that waits for your yes" width="100%"></a></p>

<p align="center"><b><a href="https://marketingosskill.netlify.app/">Try it in your browser: marketingosskill.netlify.app</a></b></p>

# Marketing OS

[![check](https://github.com/ethandacoder1/marketing-os-skill/actions/workflows/check.yml/badge.svg)](https://github.com/ethandacoder1/marketing-os-skill/actions/workflows/check.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-2450f0)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-ff4f9a)](#install)

One [Claude Code](https://claude.com/claude-code) skill that does the marketing for anything you're building: a shop, an app, a website, an event, a channel, an idea.
It writes the posts, makes the videos, audits the site and reports back. **Nothing goes out until you sign it.**

```
/marketing-os make a launch video for my bakery
```

- **It reads before it writes.** The first time it meets a project it reads the website, the code and any notes, and files what it saw with the date. What it can't find stays marked as unknown.
- **It won't make things up.** Numbers without evidence, "#1", "guaranteed": the draft is refused until they're gone.

<p align="center"><img src="docs/assets/claims.gif" alt="Typing ad copy into the claim checker. It circles the unproven number, '#1' and 'guaranteed', and marks the copy REFUSED." width="720"></p>

- **You hold the pen.** Anything that would leave your computer waits for your signature, made with a passphrase the agent never sees. Change one comma afterwards and the signature no longer fits.
- **It runs on your machine.** Plain Python, no packages to install, no extra account, no server, no tracking.

## Install

You need [Claude Code](https://claude.com/claude-code), [Git](https://git-scm.com) and Python 3.11 or newer.

**Windows**

```powershell
git clone https://github.com/ethandacoder1/marketing-os-skill; cd marketing-os-skill
python tools/install.py
```

**macOS and Linux**

```bash
git clone https://github.com/ethandacoder1/marketing-os-skill && cd marketing-os-skill
python3 tools/install.py
```

Open a new Claude Code chat, in any folder, and type `/marketing-os` followed by what you want. Keep the cloned folder where it is: the skill runs from there.

For videos, run `python tools/install.py --video` as well. See [docs/VIDEO.md](docs/VIDEO.md).

### Your signature

Drafts need no setup. Before you approve anything for the first time, make your key **in your own terminal**, in the cloned folder. Pick a passphrase and don't share it with an agent.

| | Windows | macOS and Linux |
| --- | --- | --- |
| Make your key, once | `.\mos.cmd owner-init` | `./mos.sh owner-init` |
| Read what is waiting | `.\mos.cmd review <project>` | `./mos.sh review <project>` |
| Sign one thing | `.\mos.cmd approve <project> <action>` | `./mos.sh approve <project> <action>` |

## What you can ask for

Say it in your own words. These are examples, not commands to learn.

| Ask | You get |
| --- | --- |
| `/marketing-os make a launch video for my bakery` | A video drawn by code, plus captions, covers and settings for each platform |
| `/marketing-os write a week of posts for my app` | Posts written differently for each platform |
| `/marketing-os audit my website` | A crawl of your own site, what to fix first, and what changed since last time |
| `/marketing-os what should I fix first?` | The one thing holding you back, with the evidence |
| `/marketing-os find podcasts and communities for my app` | A list with sources, and one-to-one drafts to send yourself |
| `/marketing-os plan a fair test for my pricing page` | A test plan, written before the test starts |
| `/marketing-os weekly report` | What moved and what didn't, from exports you give it. It says "insufficient data" when it is |
| `/marketing-os status` | Everything, at a glance |

## The two switches

**Daily runs** are off until you turn them on. They read your public pages, write a short brief for each project and make a backup that gets test-restored. It's plain Python, so it uses none of your Claude plan.

**The kill switch** cancels everything that is waiting and blocks anything new. Starting again takes your signature.

| | Windows | macOS and Linux |
| --- | --- | --- |
| Daily runs | `.\mos.cmd schedule on` / `off` / `status` | `./mos.sh schedule on` / `off` / `status` |
| Stop everything | `.\mos.cmd kill global "why"` | `./mos.sh kill global "why"` |

## What it doesn't do

- **It doesn't post, email or buy ads for you.** You get checked drafts and kits, and you press the button.
- **It can't promise results.** It can stop a false claim it recognises. It can't know if your idea is good.
- **The claim check is pattern matching** plus a second reviewer. It catches a lot, not everything. Read before you sign.
- **Everything is a file on your computer.** That includes the backups, so copy them somewhere else if they matter.

What's next is in [docs/ROADMAP.md](docs/ROADMAP.md).

## How it fits together

```
.claude/skills/marketing-os   the coordinator Claude reads
.claude/agents                a read-only researcher and a reviewer that can't edit
mos/                          the checks: evidence, claims, budget, signatures, schedule
config/                       policy, routing, and the pinned list of skills
vendor/                       other people's marketing skills, at audited versions
workspaces/<project>/         your projects (git ignores them)
site/                         the landing page
examples/                     an example ad and its posting kit
```

The rules are enforced in code, not only asked for in a prompt. [SECURITY.md](SECURITY.md) says what that covers and what it doesn't.

```
python tools/check.py     every test, several at a time
python tools/mutate.py    switches each safeguard off in turn and expects a test to notice
```

## The landing page

`site/` is plain HTML, CSS and JavaScript with nothing to build. On [Netlify](https://www.netlify.com), import this repository and it publishes that folder by itself, or drag `site` onto the Netlify dashboard. The request box and the claim checker on the page use the same rules as the skill: `python tools/site.py` writes them to `site/data.js`.

## Credits

Marketing OS stands on [marketingskills](https://github.com/coreyhaines31/marketingskills), [OpenMarketing](https://github.com/babakhalid/openmarketing), [demo-video](https://github.com/isaaclins/demo-video-skill) and [product-launch-motion](https://github.com/AbubakrChan/product-launch-motion). Versions and licenses are in [docs/AUDIT.md](docs/AUDIT.md).
It's an independent project, not made or endorsed by Anthropic.

[MIT](LICENSE). Contributions are welcome: start with [CONTRIBUTING.md](CONTRIBUTING.md).
