# Overnight hunt table, 27 Dec 2026 run

The overnight run started 2026-12-27T19:15:00.401307+00:00 UTC and finished 2026-12-27T19:15:03.842600+00:00 UTC.
It checked 7 offers: 3 fresh hunt offers (`night-1` to
`night-3`) plus 4 real offers already in the ledger
(`hackmas`, `real-r3-1` to `real-r3-3`), re-checked the
same way. Seven is the offer count, not the stamp count.
Each offer gets 3 stamps, one per moth, so 7 offers is
21 stamps: 3 graded that day, 18 outcome pending.
That is the whole reconciliation, 3 + 18 = 21.

The 7 offers cover only 4 distinct URLs. The fresh hunt
found the same 3 pages already in the ledger, so
`night-1`/`real-r3-1`, `night-2`/`real-r3-2` and
`night-3`/`real-r3-3` are the same pages stamped twice,
once in Round 3 and once on the overnight hunt.

## The bug, kept visible

`night-3` had a deadline of 2026-12-18T23:59:00Z, nine
days before the hunt. The old logic stamped it anyway:
all three moths stamped CHASE, and the same run then
graded all three wrong because the deadline had passed.
Those 3 wrong stamps are the only graded stamps in the
table and they stay published as they happened. The
ledger copy of the same page, `real-r3-3`, had no
deadline extracted in Round 3, so its stamps stayed
pending; the deadline only surfaced on the fresh hunt.

The fix is a guard before stamping fresh hunt offers
(`fresh_calls` in `overnight.py`): if the deadline is
before the stamp time in UTC, the moths never see the
offer and every moth gets EXPIRING with the reason
"deadline passed" recorded on the stamp. Fresh stamps
now also record their own `stamped_utc`. In this run
they did not, so the fresh rows say UNKNOWN below
rather than guessing a time inside the run. Ledger
rows carry the UTC timestamp from their Box proof file.

## All 21 stamps, actual next to simulated fix

The last two columns are a simulation, not a rerun:
the fixed guard applied to the same 7 offers at the
same run time. Only the 3 `night-3` stamps change,
CHASE/wrong becomes EXPIRING/correct, because a stamp
that does not chase a passed deadline grades correct
on that checkable fact. Simulated totals: 3 graded
(all correct), 18 pending. `state.json` was not
rewritten; the actual columns are the record.

| Offer | URL | Deadline (UTC) | Moth | Stamp (actual) | Stamped (UTC) | Outcome (actual) | Outcome checked (UTC) | Stamp (simulated fix) | Outcome (simulated fix) |
|---|---|---|---|---|---|---|---|---|---|
| night-1 | https://developerweek-2027-hackathon.devpost.com | none extracted | greedy | CHASE | UNKNOWN | pending | 2026-12-27T19:15:01.797066+00:00 | CHASE | pending |
| night-1 | https://developerweek-2027-hackathon.devpost.com | none extracted | careful | CHEW | UNKNOWN | pending | 2026-12-27T19:15:01.797066+00:00 | CHEW | pending |
| night-1 | https://developerweek-2027-hackathon.devpost.com | none extracted | skeptic | CHEW | UNKNOWN | pending | 2026-12-27T19:15:01.797066+00:00 | CHEW | pending |
| night-2 | https://dragonhacks-2027.devpost.com | 2027-01-17T23:59:00Z | greedy | CHASE | UNKNOWN | pending | 2026-12-27T19:15:01.927464+00:00 | CHASE | pending |
| night-2 | https://dragonhacks-2027.devpost.com | 2027-01-17T23:59:00Z | careful | CHASE | UNKNOWN | pending | 2026-12-27T19:15:01.927464+00:00 | CHASE | pending |
| night-2 | https://dragonhacks-2027.devpost.com | 2027-01-17T23:59:00Z | skeptic | CHASE | UNKNOWN | pending | 2026-12-27T19:15:01.927464+00:00 | CHASE | pending |
| night-3 | https://dorahacks.io/hackathon/gnome-tavern/detail | 2026-12-18T23:59:00Z | greedy | CHASE | UNKNOWN | wrong | 2026-12-27T19:15:02.023103+00:00 | EXPIRING | correct |
| night-3 | https://dorahacks.io/hackathon/gnome-tavern/detail | 2026-12-18T23:59:00Z | careful | CHASE | UNKNOWN | wrong | 2026-12-27T19:15:02.023103+00:00 | EXPIRING | correct |
| night-3 | https://dorahacks.io/hackathon/gnome-tavern/detail | 2026-12-18T23:59:00Z | skeptic | CHASE | UNKNOWN | wrong | 2026-12-27T19:15:02.023103+00:00 | EXPIRING | correct |
| hackmas | https://fly.io/hackmas/ | 2027-01-02T07:59:00Z | greedy | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.760036+00:00 | CHASE | pending |
| hackmas | https://fly.io/hackmas/ | 2027-01-02T07:59:00Z | careful | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.760036+00:00 | CHASE | pending |
| hackmas | https://fly.io/hackmas/ | 2027-01-02T07:59:00Z | skeptic | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.760036+00:00 | CHASE | pending |
| real-r3-1 | https://developerweek-2027-hackathon.devpost.com | none extracted | greedy | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.848282+00:00 | CHASE | pending |
| real-r3-1 | https://developerweek-2027-hackathon.devpost.com | none extracted | careful | CHEW | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.848282+00:00 | CHEW | pending |
| real-r3-1 | https://developerweek-2027-hackathon.devpost.com | none extracted | skeptic | CHEW | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.848282+00:00 | CHEW | pending |
| real-r3-2 | https://dragonhacks-2027.devpost.com | 2027-01-17T23:59:00Z | greedy | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.956689+00:00 | CHASE | pending |
| real-r3-2 | https://dragonhacks-2027.devpost.com | 2027-01-17T23:59:00Z | careful | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.956689+00:00 | CHASE | pending |
| real-r3-2 | https://dragonhacks-2027.devpost.com | 2027-01-17T23:59:00Z | skeptic | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:02.956689+00:00 | CHASE | pending |
| real-r3-3 | https://dorahacks.io/hackathon/gnome-tavern/detail | none extracted | greedy | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:03.072885+00:00 | CHASE | pending |
| real-r3-3 | https://dorahacks.io/hackathon/gnome-tavern/detail | none extracted | careful | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:03.072885+00:00 | CHASE | pending |
| real-r3-3 | https://dorahacks.io/hackathon/gnome-tavern/detail | none extracted | skeptic | CHASE | 2026-12-27T14:23:43.322695+00:00 | pending | 2026-12-27T19:15:03.072885+00:00 | CHASE | pending |
