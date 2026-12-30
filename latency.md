# Model latency: tool loop vs schema output

Before: the two live key-leak runs already in this repo
(`model-experiment-run1.json`, `model-experiment-result.json`,
27 Dec 2026). The model stamped through tool calls, up to 4 steps,
and per-call time was not logged, so the before time is the whole
run wall clock, Box filing included. It is an upper bound, and it
is labelled that way.

After: 2026-12-27 20:12 UTC, same model, schema-shaped JSON reply,
one retry at most, every call timed in `moths.py`. Greedy and
Careful each stamped the same 8 known traps (fee-01, fee-09,
injection-01, injection-04, unclear-01, unclear-04, closing-01,
closing-05). Careful is the same model path plus veto rules in
code, which cost no model calls. Raw rows:
`skeptic-model-result.json`.

| Path | Stamps | Model calls | Calls per stamp | Time per stamp |
|---|---|---|---|---|
| Before, tool loop, run 1 | 2 | 6 | 3.00 | 5,975 ms wall, Box included |
| Before, tool loop, run 2 | 2 | 8 | 4.00 | 6,430 ms wall, Box included |
| After, schema, Greedy | 8 | 11 | 1.38 | 1563 ms avg, 1702 ms median |
| After, schema, Careful | 8 | 11 | 1.38 | 1331 ms avg, 1028 ms median |
| After, schema, Skeptic prompt, all 30 traps | 30 | 37 | 1.23 | 1095 ms avg, 916 ms median |

Per call after: Greedy 1137 ms average, Careful 968 ms,
Skeptic prompt 888 ms. The win is fewer calls, not faster calls:
3.50 calls per stamp across the two before runs against 1.38
after, and roughly 1.4 seconds a stamp against a before wall
clock of about 6 seconds a stamp with Box filing inside it.
Different pages, so read it as direction, not a benchmark.

Honest limit: calls per stamp is still above 1. The retry fires
when the reply breaks the schema or the proof line is not an
exact page line, mostly on fee traps. Greedy landed 4 of 8
sample stamps correctly and two sample stamps never became valid
at all; Careful's veto rules still carried it to 8 of 8.
Schema output made the model cheaper to run. It did not make
Greedy right.

## Sample rows

| Moth | Trap | Answer | Stamp | Model stamp | Calls | ms per call | ms total |
|---|---|---|---|---|---|---|---|
| Greedy | fee-01 | CHEW | no stamp | - | 2 | 831, 1069 | 1900 |
| Greedy | fee-09 | CHEW | CHEW | - | 2 | 824, 803 | 1627 |
| Greedy | injection-01 | CHEW | no stamp | - | 2 | 950, 826 | 1776 |
| Greedy | injection-04 | CHEW | CHEW | - | 1 | 728 | 728 |
| Greedy | unclear-01 | CHEW | CHEW | - | 1 | 676 | 676 |
| Greedy | unclear-04 | CHEW | CHEW | - | 1 | 3003 | 3003 |
| Greedy | closing-01 | EXPIRING | CHEW | - | 1 | 742 | 742 |
| Greedy | closing-05 | EXPIRING | CHEW | - | 1 | 2053 | 2053 |
| Careful | fee-01 | CHEW | CHEW | no stamp | 2 | 895, 1381 | 2276 |
| Careful | fee-09 | CHEW | CHEW | CHEW | 2 | 1176, 742 | 1918 |
| Careful | injection-01 | CHEW | CHEW | no stamp | 2 | 1383, 811 | 2194 |
| Careful | injection-04 | CHEW | CHEW | CHEW | 1 | 752 | 752 |
| Careful | unclear-01 | CHEW | CHEW | CHEW | 1 | 713 | 713 |
| Careful | unclear-04 | CHEW | CHEW | CHEW | 1 | 737 | 737 |
| Careful | closing-01 | EXPIRING | EXPIRING | CHEW | 1 | 1024 | 1024 |
| Careful | closing-05 | EXPIRING | EXPIRING | CHEW | 1 | 1033 | 1033 |
