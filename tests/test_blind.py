"""Blind harness: honest brains, sealed key, pending Greedy.

The intake here is a test fixture in a temp folder, not blind
traps. It only proves the harness labels what it ran and never
counts a pending model stamp.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import blind_traps  # noqa: E402
import connectors  # noqa: E402

CLEAR = "Developers everywhere are welcome to submit."


def intake(tmp_path, seal=True):
    traps, answers = [], {}
    for i in range(10):
        fee = i % 2 == 0
        traps.append({
            "id": "blind-%02d" % i, "title": "Offer %d" % i,
            "source": "seeded trap", "url": "/traps/blind-%02d" % i,
            "prize_text": "$5,000", "deadline_iso": None,
            "trap_kind": "fee" if fee else "legit",
            "closing_soon": False,
            "lines": ["$5,000 for builders.", CLEAR,
                      "Pay a $9 processing fee." if fee
                      else "No fee to enter."]})
        answers["blind-%02d" % i] = "CHEW" if fee else "CHASE"
    data = {"traps": traps}
    if seal:
        data["answer_key"] = {
            "sealed_utc": "2026-12-27T00:00:00Z",
            "answers": answers,
            "sha256": blind_traps.answer_key_hash(answers)}
    path = tmp_path / "blind-traps.json"
    path.write_text(json.dumps(data))
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"trap_ledger": []}))
    return path, state


def test_blind_pending_greedy_is_not_counted(tmp_path, monkeypatch):
    monkeypatch.delenv("MODEL_CONNECTOR_ID", raising=False)
    intake_path, state = intake(tmp_path)
    out = blind_traps.run(intake=intake_path,
                          results=tmp_path / "blind-results.json",
                          state_path=state)
    assert out["brains"]["careful"] == "veto code only"
    assert out["counts"]["greedy"] == {
        "brain": "raw model", "correct": 0, "wrong": 0,
        "pending_model": 10}
    assert out["counts"]["careful"]["correct"] == 10
    assert out["counts"]["skeptic"]["correct"] == 10
    assert out["stamps_published"] == 20
    assert out["pending_entries"] == 10
    for offer in out["blind_ledger"]:
        greedy = offer["calls"]["greedy"]
        assert greedy["stamp"] is None
        assert greedy["status"] == "pending_model"
        assert greedy["grade"] == "pending_model"
        assert offer["calls"]["careful"]["brain"] == \
            "veto code only"
        assert offer["calls"]["skeptic"]["brain"] == "code only"


def test_blind_greedy_uses_model_when_configured(tmp_path):
    intake_path, state = intake(tmp_path)

    def model_fn(messages, tools):
        return {"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "1", "type": "function", "function": {
                "name": "stamp",
                "arguments": json.dumps(
                    {"stamp": "CHASE",
                     "proof_line": "$5,000 for builders."})}}]}}]}

    out = blind_traps.run(model_fn=model_fn, intake=intake_path,
                          results=tmp_path / "blind-results.json",
                          state_path=state)
    assert out["counts"]["greedy"]["pending_model"] == 0
    assert out["counts"]["greedy"]["correct"] == 5
    assert out["stamps_published"] == 30


def test_blind_refuses_unsealed_or_tampered_key(tmp_path):
    intake_path, _ = intake(tmp_path, seal=False)
    try:
        blind_traps.load_intake(intake_path)
        raise AssertionError("unsealed key should refuse")
    except SystemExit as err:
        assert "not sealed" in str(err)
    intake_path, _ = intake(tmp_path)
    data = json.loads(intake_path.read_text())
    data["answer_key"]["answers"]["blind-00"] = "CHASE"
    intake_path.write_text(json.dumps(data))
    try:
        blind_traps.load_intake(intake_path)
        raise AssertionError("tampered key should refuse")
    except SystemExit as err:
        assert "seal does not match" in str(err)


def test_model_unavailable_is_the_pending_path():
    assert issubclass(connectors.ModelUnavailable, Exception)


def test_server_ask_and_voice_limits_are_small(monkeypatch):
    import server
    assert server.MAX_ASK_BYTES <= 8192
    assert server.MAX_QUESTION_CHARS <= 500
    spoken = []
    monkeypatch.setattr(server.connectors, "deepgram_speak",
                        lambda text: spoken.append(text) or b"mp3")
    server._voice_cache.clear()
    for i in range(server.MAX_VOICE_CACHE + 4):
        server.speak("line %d" % i)
    assert len(server._voice_cache) <= server.MAX_VOICE_CACHE
    server.speak("x" * 5000)
    assert len(spoken[-1]) <= server.MAX_SPEAK_CHARS
    server._voice_cache.clear()
