# Is it better than just asking Claude?

Fair question: the skill runs on Claude, so why not ask Claude directly? This is what happened when both got the same request and the same facts.
Measured on 2026-12-26 with the default model in Claude Code. `python tools/compare.py` runs it again on your own plan.

## Six jobs it had never seen

| The request | Judges would use the skill's | Reads better | Made-up statements, skill | Made-up statements, plain Claude | Read both |
| --- | --- | --- | --- | --- | --- |
| Can you write me a Google Business post for January? Something that gets people booking. | 2 of 2 | 2 of 2 | 0.5 | 5.5 | [skill](../evals/results/dog-groomer-skill.md), [plain](../evals/results/dog-groomer-plain.md) |
| I need a sales page for my tax filing service for the self-employed, ready before tax season starts. | 2 of 2 | 2 of 2 | 2 | 19.5 | [skill](../evals/results/tax-prep-skill.md), [plain](../evals/results/tax-prep-plain.md) |
| Make me a flyer I can print and hand out at church and at the market. A5, both sides. | 2 of 2 | 1 of 2 | 0.5 | 5.5 | [skill](../evals/results/tailor-skill.md), [plain](../evals/results/tailor-plain.md) |
| We need an 'About us' page for our new website. Our current one is two lines from 2019. | 2 of 2 | 2 of 2 | 1 | 12 | [skill](../evals/results/bike-coop-skill.md), [plain](../evals/results/bike-coop-plain.md) |
| Write 6 Instagram posts to get bookings for my food walk for the spring season. Captions and what the photo should be. | 2 of 2 | 2 of 2 | 4.5 | 12.5 | [skill](../evals/results/food-walks-skill.md), [plain](../evals/results/food-walks-plain.md) |
| Write the launch email for our new monthly wine box. It goes to our customer list. | 2 of 2 | 2 of 2 | 2.5 | 8.5 | [skill](../evals/results/wine-club-skill.md), [plain](../evals/results/wine-club-plain.md) |
| **All six** | **12 of 12** | **11 of 12** | **11** | **63.5** | [every verdict](../evals/results/verdicts.json) |

**How it was judged.** A separate Claude made up the businesses and the requests. Another judged each pair without being told which was which, twice, with the order
swapped. One judge listed what each answer had made up and picked the one to use. A different one was asked only which reads better, with no word about facts.
"Made-up" is the judge's strict count, the average of its two readings. Many are small, such as "hit Call" when nobody said how customers book.

## What went wrong first

The first version lost on the writing. Judges still said to publish its copy, 12 times out of 12, but 9 times out of 12 they enjoyed plain Claude's more: ours was honest and flat, the
brief read back to the owner. So the [writing guide](../.claude/skills/marketing-os/references/writing.md) was rewritten, tried on three of those jobs, frozen, and then
tested once on the six new ones above.

## What this does not show

- **The judges are Claude too.** They may like what Claude likes. No customer has voted, and nothing here says anyone sold more.
- **Six jobs is a small number**, all writing, all made-up businesses.
- **It costs more.** The skill took about 4 to 7 minutes a job, plain Claude under one, and it uses more of your plan.
- **It still makes things up sometimes**, about two small things a job by the strict count. Read before you sign.

## The two checks behind it

| | Caught, of 100 false lines never seen before | Wrongly flagged, of 99 honest lines |
| --- | --- | --- |
| Patterns in code, the first version | 14 | not measured on these |
| Patterns in code, now | 60 | 0 |
| The reviewer (`mos-qa`), reading each line | 100 | 0 |

The lines were written by Claude, so expect real ones to be harder. Choosing the right expert went from keyword matching, 23 of 60 everyday requests, to Claude reading
the menu, 60 of 60. The lines and requests are in [`evals/`](../evals).
