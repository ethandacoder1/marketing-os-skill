# The daily run and its switch

| The owner says | Run |
| --- | --- |
| turn it on (optionally a time, or only some projects) | `schedule on --time 08:00 [--projects a b]` |
| turn it off | `schedule off` |
| is it on? did it run? | `schedule status`, then `runtime/today.md` |
| do it now | `schedule run` |
| a project was paused | fix the cause, then `schedule resume <id>` |

It is off until the owner asks for it: `schedule on` adds a task to Windows, or a line to their crontab on macOS and Linux, so run it only on their plain request.
It needs the computer on. Windows catches up on a missed run when it is next on; cron does not.

Each day, per project: refresh public pages, write the brief, once a week the weekly report, then one backup that is test-restored.
Plain Python: **no Claude usage, no cost**. It cannot approve, post, send or spend. Three failures in a row pause that project only.

`--with-claude` adds one drafting run a day (one project, in turn, at most 15 minutes). It uses the owner's Claude plan, the same allowance as their chats,
so never add it unasked. If the plan's limit is reached that step fails and says so; the rest still runs.

**Backups:** `backup` makes one now; `restore <file> --to <new folder>` never writes over the working copy. They hold everything except files over 20 MB and
anything a render makes again. They stay on this computer.
