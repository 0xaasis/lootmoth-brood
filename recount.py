"""Recount the moth scores from the proof files, not the page.

Two sources, cross-checked:

1. The Box files: ``lootmoth-scores.txt`` (the filed totals) and
   the featured proof files ``lootmoth-r<round>-<offer>-<moth>.txt``
   (one per featured stamp, six fields inside). Box holds the 24
   featured stamps only, 12 of them graded trap stamps, so the
   proof files alone cannot rebuild the full 30-trap score. They
   are tallied and checked for consistency, and the totals come
   from the scores file.
2. ``state.json`` ``trap_ledger``: all 30 traps, answer and stamp
   per moth. This is the independent recount: +3 per stamp that
   matches the answer, -2 per stamp that does not, 0 pending.

The script prints both and fails (exit 1) if they disagree.

Modes:

    python3 recount.py --local            # read box-pack/ copies
    python3 recount.py --local some/dir   # read copies elsewhere
    python3 recount.py --box              # inside a brood Sprite:
                                          # Box through the gateway
    python3 recount.py --export           # rebuild box-pack/ from
                                          # state.json fields

``--box`` only works inside a ``lootmoth-mother*`` Sprite, where
the connector gateway answers. Outside a Sprite it fails with a
clear message; use ``--local`` there. No public Box shared link
is created by this script, ever. That waits for approval.
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
MOTHS = ("careful", "skeptic", "greedy")
NAMES = {"careful": "Careful", "skeptic": "Skeptic", "greedy": "Greedy"}
PROOF_RE = re.compile(r"^lootmoth-r\d+-.+-"
                      r"(careful|skeptic|greedy)\.txt$")


def parse_scores(text):
    """lootmoth-scores.txt -> {moth_id: score}."""
    scores = {}
    for line in text.splitlines():
        parts = line.rsplit(" ", 1)
        if len(parts) == 2 and parts[0].lower() in MOTHS:
            scores[parts[0].lower()] = int(parts[1])
    return scores


def parse_proof(name, text):
    """One proof file -> dict of its six fields, or raise."""
    fields = {"file": name}
    keys = {"Moth": "moth", "Stamp": "stamp", "Offer URL": "offerUrl",
            "Exact line from the page": "exactLine",
            "Timestamp (UTC)": "timestampUtc",
            "Graded result": "gradedResult"}
    for line in text.splitlines():
        for label, key in keys.items():
            if line.startswith(label + ": "):
                fields[key] = line[len(label) + 2:]
    missing = [k for k in keys.values() if k not in fields]
    if missing:
        raise ValueError("%s missing fields %s" % (name, missing))
    if fields["moth"] not in MOTHS:
        raise ValueError("%s names unknown moth %r"
                         % (name, fields["moth"]))
    if fields["gradedResult"] not in ("correct", "wrong", "pending"):
        raise ValueError("%s has bad graded result %r"
                         % (name, fields["gradedResult"]))
    return fields


def tally_proofs(proofs):
    """Featured proof tally per moth: correct / wrong / pending."""
    tally = {m: {"correct": 0, "wrong": 0, "pending": 0}
             for m in MOTHS}
    for proof in proofs:
        tally[proof["moth"]][proof["gradedResult"]] += 1
    return tally


def recount_ledger(state):
    """Full recount from state trap_ledger, answers included."""
    out = {}
    for moth in MOTHS:
        correct = wrong = 0
        for trap in state["trap_ledger"]:
            stamp = trap["calls"][moth]["stamp"]
            if stamp == trap["answer"]:
                correct += 1
            else:
                wrong += 1
        out[moth] = {"correct": correct, "wrong": wrong,
                     "score": 3 * correct - 2 * wrong}
    return out


def read_local(directory):
    directory = Path(directory)
    scores_file = directory / "lootmoth-scores.txt"
    if not scores_file.exists():
        raise SystemExit("no lootmoth-scores.txt in %s. Run "
                         "`python3 recount.py --export` first, or "
                         "point --local at the exported copies."
                         % directory)
    proofs = [parse_proof(p.name, p.read_text())
              for p in sorted(directory.glob("lootmoth-r*.txt"))
              if PROOF_RE.match(p.name)]
    return parse_scores(scores_file.read_text()), proofs


BOX_FOLDER = "LootMoth Brood Proof"


def read_box():
    """Inside a brood Sprite only: Box through the gateway.

    Reads the proof folder, not the account root: the root still
    holds older rounds in an older file format.
    """
    import connectors
    try:
        folder_id = connectors.box_find_folder(BOX_FOLDER)
        files = connectors.box_list(folder_id) if folder_id else {}
    except connectors.ConnectorError as err:
        raise SystemExit(
            "Box gateway did not answer (%s). --box only works "
            "inside a lootmoth-mother Sprite. Outside one, use "
            "--local with the box-pack/ copies." % err)
    if not folder_id:
        raise SystemExit("Box folder %r not found." % BOX_FOLDER)
    if "lootmoth-scores.txt" not in files:
        raise SystemExit("lootmoth-scores.txt is not in Box yet.")
    scores = parse_scores(
        connectors.box_download(files["lootmoth-scores.txt"]))
    proofs = [parse_proof(name, connectors.box_download(file_id))
              for name, file_id in sorted(files.items())
              if PROOF_RE.match(name)]
    return scores, proofs


def export_pack(state, directory):
    """Rebuild box-pack/ from the fields state.json recorded when
    the files were filed in Box. Same names, same text format as
    run_round.file_proof and overnight.box_readback wrote."""
    directory = Path(directory)
    directory.mkdir(exist_ok=True)
    written = []
    for offer in state["offers"]:
        for moth, call in offer["calls"].items():
            filed = call["proof"].get("box_file")
            if not filed:
                continue
            f = filed["fields"]
            round_no = int(re.match(r"lootmoth-r(\d+)-",
                                    filed["name"]).group(1))
            text = ("LootMoth Brood, Round %d\n"
                    "Moth: %s\nStamp: %s\nOffer: %s\n"
                    "Offer URL: %s\nExact line from the page: %s\n"
                    "Timestamp (UTC): %s\nGraded result: %s\n"
                    % (round_no, moth,
                       f["stamp"], offer["title"], f["offerUrl"],
                       f["exactLine"], f["timestampUtc"],
                       f["gradedResult"]))
            (directory / filed["name"]).write_text(text)
            written.append(filed["name"])
    readback = state["box_readback"]
    lines = (["LootMoth Brood scores, %s" % state["round"]["label"],
              "Filed %s UTC" % readback["checked_utc"]]
             + ["%s %d" % (m["name"], m["score"])
                for m in state["moths"]]
             + ["Grading: +3 correct, -2 wrong, 0 pending."])
    (directory / "lootmoth-scores.txt").write_text(
        "\n".join(lines) + "\n")
    written.append("lootmoth-scores.txt")
    return sorted(written)


def report(scores, proofs, state):
    tally = tally_proofs(proofs)
    ledger = recount_ledger(state) if state else None
    print("LootMoth recount")
    print("Proof files read: %d featured stamps "
          "(Box holds featured only, not all 90 trap stamps)"
          % len(proofs))
    ok = True
    for moth in MOTHS:
        line = ("%s: score %d (scores file) | featured proofs: "
                "%d correct, %d wrong, %d pending"
                % (NAMES[moth], scores.get(moth, 0),
                   tally[moth]["correct"], tally[moth]["wrong"],
                   tally[moth]["pending"]))
        if ledger:
            rec = ledger[moth]
            line += (" | ledger recount: %d correct, %d wrong, "
                     "score %d" % (rec["correct"], rec["wrong"],
                                   rec["score"]))
            if rec["score"] != scores.get(moth):
                ok = False
                line += "  <-- MISMATCH"
        print(line)
    if ledger:
        print("Scores file and ledger recount %s."
              % ("match" if ok else "DO NOT MATCH"))
    return ok


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--local", nargs="?", const="box-pack",
                       metavar="DIR",
                       help="read exported copies (default box-pack/)")
    group.add_argument("--box", action="store_true",
                       help="read Box via the gateway (Sprite only)")
    group.add_argument("--export", action="store_true",
                       help="rebuild box-pack/ from state.json")
    parser.add_argument("--state", default=str(HERE / "state.json"),
                        help="state file for the ledger recount")
    parser.add_argument("--no-state", action="store_true",
                        help="skip the ledger recount cross-check")
    args = parser.parse_args(argv)

    state = None
    if not args.no_state and Path(args.state).exists():
        state = json.loads(Path(args.state).read_text())

    if args.export:
        if state is None:
            raise SystemExit("--export needs state.json")
        written = export_pack(state, HERE / "box-pack")
        print("Wrote %d files to box-pack/:" % len(written))
        for name in written:
            print("  " + name)
        return 0

    if args.box:
        scores, proofs = read_box()
    else:
        directory = args.local or "box-pack"
        if not Path(directory).is_absolute():
            directory = HERE / directory
        scores, proofs = read_local(directory)
    return 0 if report(scores, proofs, state) else 1


if __name__ == "__main__":
    sys.exit(main())
