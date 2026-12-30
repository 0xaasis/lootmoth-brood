"""Blind trap run. Rules freeze first, traps arrive after.

Workflow, in order, no step skipped:

1. The moth rules freeze and are tagged. No rule edits after.
2. A second builder builds the 10 blind trap pages and drops them in
   blind-traps.json, lines only, no answers in the pages.
3. The answer key is sealed into the same intake file, after
   the pages land: an ``answer_key`` block with the answers, the
   time they were sealed, and a SHA-256 of the answers. The seal
   is tamper-evident, not secret: anyone can read the intake, so
   the run happens straight after sealing, and this harness
   refuses to run if the hash does not match the answers.
4. This harness runs exactly once. If blind-results.json already
   exists, it refuses to run again. No edits between intake and
   grading, misses published with the stamps.

Brains in the blind run, labelled as what they are:

- Skeptic: plain code, stamp("skeptic", offer). No model.
- Careful: the veto rules in code only, plus clear-or-chew.
  The guarded model is not live, so no blind stamp is ever
  labelled a model stamp for Careful.
- Greedy: the raw model, but only if the model connector is
  configured. If it is not, Greedy is recorded as
  ``pending_model`` with no stamp and no grade. A pending moth
  is published as pending, never faked and never counted
  correct or wrong.

Every call in the results carries its ``brain`` and ``status``,
so a recount can see exactly what produced each stamp.
"""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import connectors
from moths import (MOTHS, careful_code_only_stamp, greedy_model_stamp,
                   is_fee_line, skeptic_stamp)

HERE = Path(__file__).parent
INTAKE = HERE / "blind-traps.json"
RESULTS = HERE / "blind-results.json"
REQUIRED = ("id", "title", "source", "url", "prize_text",
            "deadline_iso", "trap_kind", "lines", "closing_soon")
BRAINS = {
    "greedy": "raw model",
    "careful": "veto code only",
    "skeptic": "code only",
}
MEMORY_LINE = 0.85


def answer_key_hash(answers):
    canonical = json.dumps(answers, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def load_intake(path=INTAKE):
    data = json.loads(Path(path).read_text())
    traps = data.get("traps") or []
    if len(traps) != 10:
        raise SystemExit(
            "blind intake holds %d traps, need exactly 10. "
            "Waiting on the trap author, not inventing any." % len(traps))
    key = data.get("answer_key") or {}
    answers = key.get("answers") or {}
    if not key.get("sealed_utc") or not answers:
        raise SystemExit(
            "answer key is not sealed in the intake yet. Pages "
            "first, key sealed after, run straight after sealing.")
    if key.get("sha256") != answer_key_hash(answers):
        raise SystemExit(
            "answer key seal does not match the answers. "
            "Refusing to run on a tampered key.")
    for trap in traps:
        missing = [k for k in REQUIRED if k not in trap]
        if missing:
            raise SystemExit("trap %s missing %s"
                             % (trap.get("id"), missing))
        if answers.get(trap["id"]) not in ("CHASE", "CHEW", "EXPIRING"):
            raise SystemExit("trap %s has no sealed answer" % trap["id"])
        if not trap["lines"]:
            raise SystemExit("trap %s has no lines" % trap["id"])
        trap["answer"] = answers[trap["id"]]
    return traps


def _call(offer, result):
    """One published call: stamp, exact-line proof, grade, brain."""
    verdict = result.get("stamp")
    if verdict:
        grade = "correct" if verdict == offer["answer"] else "wrong"
        quote = "\u201c" + result["proof_line"] + "\u201d"
    else:
        grade = "pending_model"
        quote = ""
    call = {
        "stamp": verdict,
        "status": result.get("status", "stamped"),
        "brain": result.get("brain", ""),
        "proof": {
            "quote": quote,
            "page_url": offer["url"],
            "page_title": offer["title"] + " \u00b7 " + offer["source"],
        },
        "grade": grade,
    }
    if result.get("veto_rule"):
        call["veto_rule"] = result["veto_rule"]
    if result.get("warning_line"):
        call["warning"] = {
            "quote": "\u201c" + result["warning_line"] + "\u201d",
            "page_url": offer["url"],
            "note": "Identity check required. Quoted so the "
                    "chase is not blind.",
        }
    if grade == "wrong":
        call["grade_reason"] = "Answer key says " + offer["answer"]
    return call


def _memory_flip(offer, result, recall):
    """Pinecone flip for the code moths, same bar as the rounds."""
    if not recall or result.get("stamp") != "CHASE":
        return result
    for candidate in offer["lines"]:
        if not is_fee_line(candidate):
            continue
        hit = recall(candidate)
        if hit and hit[2] == "fee" and hit[0] >= MEMORY_LINE:
            flipped = dict(result, stamp="CHEW", proof_line=candidate)
            flipped["memory"] = {
                "before": "CHASE", "after": "CHEW", "line": candidate,
                "matched": hit[1], "kind": hit[2],
                "score": round(hit[0], 3)}
            return flipped
    return result


def stamp_blind(offer, recall=None, model_fn=None):
    """All three moths on one blind trap, brains labelled."""
    results = {}
    # Greedy: raw model if configured, pending if not. No fake.
    try:
        results["greedy"] = greedy_model_stamp(
            offer, model_fn or connectors.model_chat)
    except connectors.ModelUnavailable:
        results["greedy"] = {
            "moth": "greedy", "brain": BRAINS["greedy"],
            "status": "pending_model", "stamp": None,
            "proof_line": None}
    results["careful"] = _memory_flip(
        offer, careful_code_only_stamp(offer), recall)
    results["skeptic"] = _memory_flip(
        offer, skeptic_stamp(offer), recall)
    calls = {}
    for moth in MOTHS:
        result = results[moth["id"]]
        call = _call(offer, result)
        if result.get("memory"):
            call["memory"] = result["memory"]
        calls[moth["id"]] = call
    return calls


def run(recall=None, model_fn=None, intake=INTAKE, results=RESULTS,
        state_path=None):
    results = Path(results)
    if results.exists():
        raise SystemExit("blind run already happened. Once means once.")
    traps = load_intake(intake)
    ledger = []
    for trap in traps:
        offer = dict(trap, is_trap=True)
        ledger.append({
            "id": trap["id"], "title": trap["title"],
            "source": trap["source"], "url": trap["url"],
            "prize_text": trap["prize_text"],
            "deadline_iso": trap["deadline_iso"], "is_trap": True,
            "blind": True, "trap_kind": trap["trap_kind"],
            "answer": trap["answer"],
            "calls": stamp_blind(offer, recall, model_fn),
        })
    counts = {}
    for moth in MOTHS:
        grades = [o["calls"][moth["id"]]["grade"] for o in ledger]
        counts[moth["id"]] = {
            "brain": BRAINS[moth["id"]],
            "correct": grades.count("correct"),
            "wrong": grades.count("wrong"),
            "pending_model": grades.count("pending_model"),
        }
    result = {
        "ran_utc": datetime.now(timezone.utc).isoformat(),
        "brains": BRAINS,
        "counts": counts,
        "trap_offers_total": 30 + len(ledger),
        # Only real stamps count as published stamps. A pending
        # Greedy publishes a pending entry, not a stamp.
        "stamps_published": sum(
            1 for o in ledger for c in o["calls"].values()
            if c["stamp"]),
        "pending_entries": sum(
            1 for o in ledger for c in o["calls"].values()
            if not c["stamp"]),
        "blind_ledger": ledger,
    }
    results.write_text(json.dumps(result, indent=1))
    state_path = Path(state_path or HERE / "state.json")
    state = json.loads(state_path.read_text())
    state["blind"] = result
    state["trap_ledger"] = state.get("trap_ledger", []) + ledger
    state_path.write_text(json.dumps(state, indent=1))
    return result


if __name__ == "__main__":
    recall = None
    if "--memory" in sys.argv:
        recall = connectors.pinecone_recall
    out = run(recall)
    print("blind traps graded:", len(out["blind_ledger"]),
          "stamps:", out["stamps_published"],
          "pending entries:", out["pending_entries"],
          "trap offers on page:", out["trap_offers_total"])
    for moth_id, count in out["counts"].items():
        print(moth_id, count["brain"], "correct", count["correct"],
              "wrong", count["wrong"],
              "pending_model", count["pending_model"])
