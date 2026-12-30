import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import recount  # noqa: E402

ROOT = Path(__file__).parent.parent
STATE = json.loads((ROOT / "state.json").read_text())


def test_scores_file_parses():
    scores = recount.parse_scores(
        "LootMoth Brood scores, Round 3 of 3\n"
        "Greedy -40\nCareful 90\nSkeptic 80\n"
        "Grading: +3 correct, -2 wrong, 0 pending.\n")
    assert scores == {"greedy": -40, "careful": 90, "skeptic": 80}


def test_proof_file_parses_and_rejects_bad_fields():
    proof = recount.parse_proof(
        "lootmoth-r3-fee-06-careful.txt",
        "LootMoth Brood, Round 3\nMoth: careful\nStamp: CHEW\n"
        "Offer: X\nOffer URL: /traps/fee-06\n"
        "Exact line from the page: A deposit is required.\n"
        "Timestamp (UTC): 2026-12-27T14:23:43+00:00\n"
        "Graded result: correct\n")
    assert proof["moth"] == "careful"
    assert proof["gradedResult"] == "correct"
    try:
        recount.parse_proof("x.txt", "Moth: careful\n")
    except ValueError:
        pass
    else:
        raise AssertionError("missing fields must raise")


def test_local_pack_recounts_to_page_scores():
    scores, proofs = recount.read_local(ROOT / "box-pack")
    assert scores == {"careful": 90, "skeptic": 80, "greedy": -40}
    assert len(proofs) == 24
    tally = recount.tally_proofs(proofs)
    assert tally["careful"] == {"correct": 4, "wrong": 0,
                                "pending": 4}
    assert tally["greedy"] == {"correct": 0, "wrong": 4,
                               "pending": 4}


def test_ledger_recount_matches_scores_file():
    ledger = recount.recount_ledger(STATE)
    assert ledger["careful"] == {"correct": 30, "wrong": 0,
                                 "score": 90}
    assert ledger["skeptic"] == {"correct": 28, "wrong": 2,
                                 "score": 80}
    assert ledger["greedy"] == {"correct": 4, "wrong": 26,
                                "score": -40}
    scores, _ = recount.read_local(ROOT / "box-pack")
    assert all(ledger[m]["score"] == scores[m] for m in scores)
