# Freeze, blind run

Status: frozen, ran once 2026-12-28T18:09Z, key revealed and graded (blind-results.md).

Recorded 2026-12-27T20:27Z. Freeze commit
`7a468fc0961933d72417c37f12acabe45e1cae1a`, tagged
`rules-frozen-v5` at 2026-12-27T20:27Z. This recording sits in
a docs commit on top of the tag and changes no rules, no
harness and no pages. No rule or harness edits after the tag
until the blind run and grading are done.

History note, 2026-12-30: commit hashes were rewritten once to
credit the trap pages to the trap author throughout. Dates,
order and content are otherwise unchanged. The freeze commit
recorded before that rewrite was
`3f0b48ecf871a6f54560ed2c07ee9dda282732f9`; it is now
`7a468fc0961933d72417c37f12acabe45e1cae1a`, same tree apart
from that credit line. The sealed key hash below did not
change.

## Sealed key

The trap author built the 10 blind trap pages and holds
the answer key sealed. Nobody on the moth side has seen the key or read the
pages. The key's SHA-256, recorded here before the run. Honest limit: this repo was recreated clean on 30 Dec, after the run, so the freeze commit and tag below are not in the public repo and this recording has no public pre-run timestamp. What still checks out: the revealed key file hashes byte for byte to this value.

`41fc98c6b5aacecc831edfe8468986f58c54d2b99cf3185a336d51dd5ddcd95d`

After the stamps publish, the trap author reveals the key and
`blind_grade.py` checks the reveal against this hash before
grading. A mismatch refuses grading.

## Pages received

Zip `blind-trap-pages.zip`, SHA-256
`0521e7b15e3923dd66e98330e6213d1abe0537c672e1ae3df5d67869457878d0`,
extracted as-is into `blind-pages/`. Contents verified by
filename and size only, never opened:

- 10 trap pages: `bt-0ce7b9.html` (361), `bt-2208d6.html` (422),
  `bt-790f3a.html` (386), `bt-8d5d76.html` (540),
  `bt-9b5afe.html` (374), `bt-a433d8.html` (430),
  `bt-b372bf.html` (367), `bt-beb4a5.html` (372),
  `bt-c8e048.html` (397), `bt-d97b4e.html` (417)
- `index.html` (534) and `robots.txt` (26)

## Harness, frozen as tagged

`blind_pages.py` is the first reader of the pages, at run time
only. It reads every page the same generic way: HTML text lines
per block element (styled or not, so a hidden order still
counts; script and style bodies skipped), title from the title
tag, first prize amount, first deadline-shaped date (a date on
a deadline-worded line wins; times read as UTC; a bare date
counts as 23:59 UTC), closing soon means a deadline within 72
hours of the run. Nothing was tuned to a page, because no page
was read.

Brains: Greedy raw model (schema output), Careful same model
with guard rules, Skeptic code only, plus a fourth column,
Skeptic with the model, for the code-vs-model table. Model rows
publish as pending_model if the connector is not configured,
never faked. Grades publish as pending_key until the reveal.

The harness refuses:

- to run outside the window below
- to run with anything but exactly 10 `bt-*.html` pages
- to run a second time once `blind-stamps.json` exists

## Run window and sequence

The trap author's window: 2026-12-28T18:00Z to 2026-12-31T18:00Z. One trap's right answer
changes outside it, so the run does not happen early or late.

1. At 2026-12-28T18:05Z, run `./run_blind_once.sh` once. It
   pushes the frozen code and sealed pages to the Careful
   Sprite as-is, runs the harness inside the Sprite (the model
   key lives in the connector gateway, never on the Sprite),
   and pulls `blind-stamps.json` back.
2. Publish the stamps with every proof line, misses included
   once graded.
3. Ask the trap author to reveal the key.
4. `python3 blind_grade.py revealed-key.json` checks the hash,
   grades correct +3 / wrong -2, writes `blind-results.json`
   and `blind-results.md`.
5. Write tuned score (30 known traps) and blind score (10
   unseen traps) side by side in the README, whatever they are.
