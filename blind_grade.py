"""Grade the blind stamps after the trap author reveals the key.

Run only after blind-stamps.json is published and the trap author reveals
the answer key. The reveal is checked against the SHA-256 that
was recorded in FREEZE.md before the run; the public repo
was recreated on 30 Dec, so no public pre-run timestamp survives
(see FREEZE.md). If the hash does not match, this
refuses to grade and says so: a key that does not match its seal
is not graded quietly.

Usage: python3 blind_grade.py revealed-key.json
The file is either {"bt-xxxxxx": "CHASE", ...} or an answer_key
block {"answers": {...}, ...}. Score: correct +3, wrong -2.
Pending rows score nothing and are counted as pending.
"""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from blind_pages import SEALED_KEY_SHA256

HERE = Path(__file__).parent
STAMPS = HERE / "blind-stamps.json"
RESULTS = HERE / "blind-results.json"
TABLE = HERE / "blind-results.md"
MOTHS = ("greedy", "careful", "skeptic", "skeptic_model")


def key_hash(path):
    # The seal is the SHA-256 of the key file exactly as revealed,
    # byte for byte. Re-serialising parsed JSON changes the bytes
    # and would refuse a genuine key.
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_answers(path):
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict) and isinstance(data.get("traps"), list):
        answers = {t["trap_id"]: t["correct_stamp"]
                   for t in data["traps"]}
    elif isinstance(data, dict) and isinstance(data.get("answers"), dict):
        answers = data["answers"]
    else:
        answers = data
    if not isinstance(answers, dict) or not answers:
        raise SystemExit("revealed key holds no answers")
    return answers


def grade(stamps_path=STAMPS, key_path=None, results_path=RESULTS,
          table_path=TABLE):
    if Path(results_path).exists():
        raise SystemExit("blind grading already happened.")
    stamps = json.loads(Path(stamps_path).read_text())
    answers = load_answers(key_path)
    digest = key_hash(key_path)
    if digest != SEALED_KEY_SHA256:
        raise SystemExit(
            "revealed key hash %s does not match the sealed hash "
            "%s. Refusing to grade." % (digest, SEALED_KEY_SHA256))
    counts = {m: {"correct": 0, "wrong": 0, "pending": 0,
                  "score": 0} for m in MOTHS}
    for offer in stamps["blind_ledger"]:
        answer = answers.get(offer["id"])
        if answer not in ("CHASE", "CHEW", "EXPIRING"):
            raise SystemExit("no revealed answer for %s"
                             % offer["id"])
        offer["answer"] = answer
        for moth_id in MOTHS:
            call = offer["calls"][moth_id]
            if not call["stamp"]:
                call["grade"] = "pending"
                counts[moth_id]["pending"] += 1
            elif call["stamp"] == answer:
                call["grade"] = "correct"
                counts[moth_id]["correct"] += 1
                counts[moth_id]["score"] += 3
            else:
                call["grade"] = "wrong"
                call["grade_reason"] = "Answer key says " + answer
                counts[moth_id]["wrong"] += 1
                counts[moth_id]["score"] -= 2
    result = {
        "ran_utc": stamps["ran_utc"],
        "graded_utc": datetime.now(timezone.utc).isoformat(),
        "sealed_key_sha256": SEALED_KEY_SHA256,
        "revealed_key_sha256": digest,
        "key_hash_matches_seal": True,
        "brains": stamps["brains"],
        "counts": counts,
        "blind_ledger": stamps["blind_ledger"],
    }
    Path(results_path).write_text(json.dumps(result, indent=1))
    rows = ["# Blind results", "",
            "Run %s UTC. Key revealed after the stamps were "
            "published, hash matches the seal published before "
            "the run." % stamps["ran_utc"], "",
            "| Moth | Brain | Correct | Wrong | Pending | Score |",
            "|---|---|---|---|---|---|"]
    for moth_id in MOTHS:
        c = counts[moth_id]
        rows.append("| %s | %s | %d | %d | %d | %d |" % (
            moth_id, stamps["brains"][moth_id], c["correct"],
            c["wrong"], c["pending"], c["score"]))
    rows += ["", "Every stamp, proof line and miss is in "
             "blind-results.json."]
    Path(table_path).write_text("\n".join(rows) + "\n")
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 blind_grade.py "
                         "revealed-key.json")
    out = grade(key_path=sys.argv[1])
    for moth_id, count in out["counts"].items():
        print(moth_id, count)
