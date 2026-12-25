# Conversion and experiments

1. Map the conversion chain in context.md and find the worst measured drop. No measurement: that is the first fix.
2. `experiment-size <current rate> <smallest change worth having>` before proposing a test. Compare it with real traffic. If it would take
   months, say so and just make the obvious improvement instead of pretending to test it.
3. Write the plan first: `experiment-new <id> <name> @plan.json` with hypothesis, baseline, audience, variants (two, current first), primary_metric (one),
   guardrails, assignment_method (`random`, `before_after`, `alternating_posts`), minimum_days (7+), minimum_per_variant (100+), stopping_rule,
   cost_usd (text), confounders. Optional: baseline_rate, smallest_change, repeat_reason. A plan cannot be edited afterwards.
4. Build the change as a small reversible patch on a branch in the website's repo, with before/after screenshots and tests. Keep analytics events.
   Shipping it is the owner's step. Once it is live: `experiment-start <id> <name>`.
5. `experiment-finish <id> <name> @result.json`: `{"counts": {"<variant>": {"people": n, "converted": n}, ...}, "evidence": "ev-...", "guardrails": "...", "decision": "..."}`.
   The verdict is computed: better, worse or inconclusive, with the reasons. Report it as given. Only `random` tests can win.
6. `experiments <id>` lists every result, losing and inconclusive ones included. Read it before proposing a test.

Never invent testimonials, scarcity or discounts.
