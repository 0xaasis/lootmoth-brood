# box-pack: exported copies of the Box proof files

These 25 files are local copies of what is filed in Box:
24 featured proof files (`lootmoth-r3-<offer>-<moth>.txt`, six
fields each: moth, stamp, offer URL, exact line, UTC timestamp,
graded result) plus `lootmoth-scores.txt` with the filed totals
(Careful 90, Skeptic 80, Greedy -40).

They were rebuilt by `python3 recount.py --export` from the
fields `state.json` recorded when each file was filed in Box,
in the same text format the filing code wrote. They are copies
for recounting outside a Sprite, not a second source of truth:
inside a brood Sprite, `python3 recount.py --box` reads the
real Box files through the connector gateway.

Box folder status: done 2026-12-28 inside the Careful Sprite
through the connector gateway. The `LootMoth Brood Proof`
folder holds 26 files: the 24 featured proof files,
`lootmoth-scores.txt` and `hunt-table.md`. The originals filed
by `run_round.py` and `overnight.py` still sit in the account
root next to older rounds, so `recount.py --box` reads the
folder, not the root.

Public link status: NOT created. A public shared link on the
proof folder waits for explicit approval. Nothing in this pack
creates one.

Recount:

    python3 recount.py --local    # these copies + state ledger
    python3 recount.py --box      # real Box, inside a Sprite

Honest scope: Box holds the 24 featured stamps only. The full
30-trap score recounts from the `trap_ledger` in `state.json`,
and `recount.py` cross-checks the two and fails if they differ.
