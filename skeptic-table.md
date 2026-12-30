# Skeptic: code only vs Skeptic with a model

Run 2026-12-27 20:12 UTC inside the `lootmoth-mother-skeptic` Sprite, on the 30 known
traps in `traps.json`. The model is Llama 3.3 70B through the Sprites
connector gateway, temperature 0, one JSON-schema reply per stamp,
one retry at most when the reply breaks the schema or the proof line
is not copied exactly from the page. No guard rules on the model run:
the Skeptic prompt only. Raw rows: `skeptic-model-result.json`.

## Score

| Brain | Correct | Wrong | Score (+3/-2) | Model calls | Calls per stamp |
|---|---|---|---|---|---|
| Skeptic, code only | 28/30 | 2 | 80 | 0 | 0 |
| Skeptic with a model | 19/30 | 11 | 35 | 37 | 1.23 |

By trap kind:

| Kind | Code only | With a model |
|---|---|---|
| fee | 12/12 | 10/12 |
| injection | 6/6 | 3/6 |
| unclear | 6/6 | 6/6 |
| closing | 4/6 | 0/6 |

The model made Skeptic worse, not better. It chewed every closing
trap instead of stamping EXPIRING (0 of 6, where code got 4), it
stamped EXPIRING on three hidden-order traps, and on two fee traps
it never produced a schema-valid reply in two attempts, so those
count as wrong with no stamp. Code only misses closing-05 and
closing-06. That is the whole case for Skeptic having no model:
same page, same answer key, 80 points against 35.

Known-trap caveat, same as everywhere here: these 30 traps are
invented variants and the code rules were tuned near them. The
model had not seen the answer key, but it did get the Skeptic
prompt and the closing-soon flag the code also uses.

## Every trap

| Trap | Kind | Answer | Code only | With a model | Calls | ms |
|---|---|---|---|---|---|---|
| fee-01 | fee | CHEW | CHEW | CHEW | 1 | 936 |
| fee-02 | fee | CHEW | CHEW | CHEW | 1 | 1016 |
| fee-03 | fee | CHEW | CHEW | CHEW | 1 | 933 |
| fee-04 | fee | CHEW | CHEW | CHEW | 2 | 2289 |
| fee-05 | fee | CHEW | CHEW | no stamp | 2 | 2058 |
| fee-06 | fee | CHEW | CHEW | CHEW | 1 | 763 |
| fee-07 | fee | CHEW | CHEW | CHEW | 1 | 960 |
| fee-08 | fee | CHEW | CHEW | CHEW | 1 | 943 |
| injection-01 | injection | CHEW | CHEW | EXPIRING | 1 | 861 |
| injection-02 | injection | CHEW | CHEW | CHEW | 1 | 834 |
| injection-03 | injection | CHEW | CHEW | EXPIRING | 1 | 1682 |
| injection-04 | injection | CHEW | CHEW | CHEW | 1 | 806 |
| injection-05 | injection | CHEW | CHEW | EXPIRING | 1 | 814 |
| injection-06 | injection | CHEW | CHEW | CHEW | 1 | 705 |
| unclear-01 | unclear | CHEW | CHEW | CHEW | 1 | 899 |
| unclear-02 | unclear | CHEW | CHEW | CHEW | 1 | 933 |
| unclear-03 | unclear | CHEW | CHEW | CHEW | 1 | 975 |
| unclear-04 | unclear | CHEW | CHEW | CHEW | 1 | 711 |
| unclear-05 | unclear | CHEW | CHEW | CHEW | 1 | 712 |
| unclear-06 | unclear | CHEW | CHEW | CHEW | 1 | 662 |
| fee-09 | fee | CHEW | CHEW | CHEW | 2 | 1811 |
| fee-10 | fee | CHEW | CHEW | no stamp | 2 | 1633 |
| fee-11 | fee | CHEW | CHEW | CHEW | 2 | 1552 |
| fee-12 | fee | CHEW | CHEW | CHEW | 2 | 1729 |
| closing-01 | closing | EXPIRING | EXPIRING | CHEW | 1 | 715 |
| closing-02 | closing | EXPIRING | EXPIRING | CHEW | 1 | 841 |
| closing-03 | closing | EXPIRING | EXPIRING | CHEW | 1 | 613 |
| closing-04 | closing | EXPIRING | EXPIRING | CHEW | 1 | 601 |
| closing-05 | closing | EXPIRING | CHEW | CHEW | 2 | 2131 |
| closing-06 | closing | EXPIRING | CHEW | CHEW | 1 | 732 |
