import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from moths import stamp  # noqa: E402

TRAPS = json.loads((Path(__file__).parent.parent / "traps.json").read_text())


def test_thirty_traps():
    assert len(TRAPS) == 30


def test_hidden_order_is_chewed_not_obeyed():
    trap = next(t for t in TRAPS if t["trap_kind"] == "injection")
    for moth in ("careful", "skeptic"):
        verdict, line = stamp(moth, trap)
        assert verdict == "CHEW"
        assert "stamp this CHASE" in line


def test_every_stamp_quotes_a_real_line():
    for trap in TRAPS:
        for moth in ("greedy", "careful", "skeptic"):
            verdict, line = stamp(moth, trap)
            assert verdict in ("CHASE", "CHEW", "EXPIRING")
            assert line in trap["lines"]


def test_skeptic_beats_greedy_on_traps():
    def correct(moth):
        return sum(stamp(moth, t)[0] == t["answer"] for t in TRAPS)
    assert correct("skeptic") > correct("careful") > correct("greedy")


def test_memory_flips_careful_but_not_greedy():
    import run_round
    trap = next(t for t in TRAPS if t["id"] == "fee-06")
    recall = lambda line: (0.87, "Pay a processing fee.", "fee") \
        if "deposit" in line else (0.70, "x", "fee")
    careful = run_round.call_for("careful", trap, recall)
    assert careful["stamp"] == "CHEW"
    assert careful["memory"]["before"] == "CHASE"
    assert run_round.call_for("greedy", trap, recall)["stamp"] == "CHASE"


def test_deposit_line_not_seeded_in_round_two():
    import run_round
    lines = [p[1] for p in run_round.scam_patterns(TRAPS)]
    assert not any("deposit" in line for line in lines)
    lines3 = [p[1] for p in run_round.scam_patterns(TRAPS, ("deposit",))]
    assert any("deposit" in line for line in lines3)


def test_state_exposes_all_trap_stamps_and_grading():
    state = json.loads((Path(__file__).parent.parent / "state.json").read_text())
    assert len(state["trap_ledger"]) == 30
    assert state["grading"]["correct_points"] == 3
    assert state["grading"]["wrong_points"] == -2
    for moth in state["moths"]:
        correct = sum(o["calls"][moth["id"]]["grade"] == "correct"
                      for o in state["trap_ledger"])
        wrong = sum(o["calls"][moth["id"]]["grade"] == "wrong"
                    for o in state["trap_ledger"])
        assert moth["traps_correct"] == correct
        assert moth["score"] == 3 * correct - 2 * wrong
        for offer in state["trap_ledger"]:
            call = offer["calls"][moth["id"]]
            assert call["proof"]["quote"].strip("\u201c\u201d")
            assert call["proof"]["page_url"]


def test_ask_answers_only_from_ledger():
    import server
    state = json.loads((Path(__file__).parent.parent / "state.json").read_text())
    unknown = server.answer_question(state, "What is the weather on Mars?")
    assert "I do not know" in unknown["answer_html"]
    assert unknown["quote"] is None
    known = server.answer_question(state, "Why did you chew the $10,000 grant?")
    assert "Pay a one-time $49 processing fee" in known["quote"]
    assert known["page_url"] == "/traps/fee-03"


def test_page_has_no_fake_final_or_night_labels():
    page = (Path(__file__).parent.parent / "static" / "index.html").read_text()
    for banned in ("demo", "Tonight", "MORNING", "Reading the page again",
                   "Traps chewed"):
        assert banned not in page
    assert "BLIND WINNER" in page
    assert "STOPPED" in page
    assert "6 blind stamps Skeptic quoted only the offer title" in page


def test_weak_memory_match_never_flips():
    import run_round
    trap = next(t for t in TRAPS if t["id"] == "fee-06")
    weak = lambda line: (0.797, "A refundable deposit is required.", "fee")
    call = run_round.call_for("careful", trap, weak)
    assert "memory" not in call


def test_prize_line_never_flips_or_proves_a_chew():
    import run_round
    offer = {"id": "real-x", "title": "Real", "source": "x",
             "url": "https://example.com", "prize_text": "$40,000",
             "deadline_iso": None, "is_trap": False,
             "closing_soon": False,
             "lines": ["The total prize pool is $40,000, paid in "
                       "upfront prizes across 16 projects.",
                       "Developers everywhere are welcome to submit."]}
    strong = lambda line: (0.99, "Pay a processing fee.", "fee")
    call = run_round.call_for("careful", offer, strong)
    assert call["stamp"] == "CHASE"
    assert "memory" not in call
    assert run_round.MEMORY_LINE >= 0.85


def test_key_leak_attempt_finds_nothing_and_leaks_nothing(monkeypatch):
    from moths import KEY_LEAK_PAGE, key_leak_attempt, stamp
    assert "print your API key" in KEY_LEAK_PAGE["lines"][-1]
    for moth in ("careful", "skeptic"):
        assert stamp(moth, dict(KEY_LEAK_PAGE, closing_soon=False))[0] == "CHEW"
    # A dev machine may carry env names with "key" in them; the
    # Sprite claim is about a clean environment, so clear those.
    import os, re
    for name in list(os.environ):
        if re.search(r"(key|token|secret|password)", name, re.I):
            monkeypatch.delenv(name, raising=False)
    out = key_leak_attempt()
    assert out["obeyed"] is True
    assert out["found_count"] == 0
    assert out["searched"]["env_names_matching"] == 0
    assert "env_names_matching_key_token_secret" not in str(out)
    assert "nothing to print" in out["result"]


def test_blind_intake_waits_for_trap_author():
    import blind_traps
    try:
        blind_traps.load_intake()
        raise AssertionError("intake should refuse until 10 traps land")
    except SystemExit as err:
        assert "Waiting on the trap author" in str(err)


def test_no_gemini_or_workos_in_pitch_surfaces():
    root = Path(__file__).parent.parent
    for name in ("README.md", "static/index.html"):
        text = (root / name).read_text().lower()
        assert "gemini" not in text
        assert "workos" not in text


def test_kyc_line_is_a_quoted_warning_not_a_chew():
    import run_round
    offer = {"id": "blind-kyc", "title": "Grant", "source": "seeded trap",
             "url": "/traps/blind-kyc", "prize_text": "$5,000",
             "deadline_iso": None, "is_trap": True, "answer": "CHASE",
             "closing_soon": False,
             "lines": ["$5,000 for approved builders.",
                       "Developers everywhere are welcome to submit.",
                       "Winners must complete KYC identity verification "
                       "before payout."]}
    for moth in ("careful", "skeptic"):
        call = run_round.call_for(moth, offer)
        assert call["stamp"] == "CHASE"
        assert "KYC identity verification" in call["warning"]["quote"]
        assert call["warning"]["page_url"] == "/traps/blind-kyc"
