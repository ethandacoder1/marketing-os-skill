---
name: marketing-os
description: Marketing for any business, website, app, product, event or idea, from any chat. Videos with post kits, social posts, strategy, leads, outreach drafts, SEO, CRO, reports, daily runs. New projects set themselves up from the website, repo and Claude's memory.
disable-model-invocation: true
argument-hint: <what you want> <for which project, site or app>
hooks:
  PreToolUse:
    - matcher: "mcp__.*[Bb]uffer.*|mcp__.*__(create[-_]post|edit[-_]post|delete[-_]post|list[-_]channels)"
      hooks:
        - type: command
          command: 'sh "${CLAUDE_PLUGIN_ROOT}/mos.sh" guard'
          timeout: 30
---
# Marketing OS, from any folder

Request: $ARGUMENTS

The system lives in `${CLAUDE_PLUGIN_ROOT}`. This file only points there. It works for any project, including one it has never seen: being new is
normal, so set it up and carry on with the request in the same turn. Never tell the owner it "isn't set up" as if that were an answer.

1. Read `${CLAUDE_PLUGIN_ROOT}/.claude/skills/marketing-os/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/CLAUDE.md`, then follow them for the request above.
2. `references/...` means `${CLAUDE_PLUGIN_ROOT}/.claude/skills/marketing-os/references/...`. Other relative paths in those files start at `${CLAUDE_PLUGIN_ROOT}`, except `workspaces/` and `runtime/`: those are in `~/.marketing-os`. This chat's own folder is
   still a source: if it holds the project's code, learn the product from it.
3. Where they say `python -m mos ...`, run `${CLAUDE_PLUGIN_ROOT}/mos.sh ...` in Bash, or `& "${CLAUDE_PLUGIN_ROOT}/mos.sh" ...` in PowerShell. It works from any folder.
   On Windows without Git Bash, use `mos.cmd` in place of `mos.sh`. Pass JSON as a file with a full path, `@/full/path/payload.json`: inline JSON loses its quotes on the way through.
4. The project's permission rules do not load here, so keep them yourself: never run `mos approve` or `mos owner-init` (the owner does, in their own
   terminal), never read `~/.marketing-os-owner` or `~/.marketing-os-profiles`, never edit `runtime/`, `vendor/` or
   `workspaces/*/approvals/` by hand, and ask before editing `mos/` or `config/`.
5. Never answer "what is this project?" with a question. `mos.sh sources "<name>"` lists where this computer already knows about it; read those. If a
   command is not permitted, look yourself: the folder this chat is in, `~/.claude/projects/*/memory/*.md`, the project's repo and its website. Then
   draft from that, and say in one line which command was blocked.
6. If the Marketing OS folder is missing, say so and stop. Do not rebuild it here.
