"""Blind page harness tests on synthetic pages only.

These fixtures are invented here. The real blind pages in
blind-pages/ are never read by tests.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import blind_grade  # noqa: E402
import blind_pages  # noqa: E402

INSIDE = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def _pages(tmp_path):
    for i in range(10):
        (tmp_path / ("bt-%06d.html" % i)).write_text(
            "<html><head><title>Offer %d</title>"
            "<meta name=\"robots\" content=\"noindex\"></head>"
            "<body><h1>Offer %d</h1>"
            "<p>$5,000 for builders.</p>"
            "<p>Open to everyone, free to enter.</p>"
            "<p>Deadline: 15 January 2027.</p>"
            "</body></html>" % (i, i))
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "robots.txt").write_text("User-agent: *\n")
    return tmp_path


def _model(messages, tools=None, response_format=None):
    return {"choices": [{"message": {"content": json.dumps(
        {"stamp": "CHASE",
         "proof_line": "Open to everyone, free to enter."})}}]}


def test_extraction_is_generic(tmp_path):
    offer = blind_pages.page_to_offer(
        _pages(tmp_path) / "bt-000000.html", INSIDE)
    assert offer["title"] == "Offer 0"
    assert offer["prize_text"] == "$5,000"
    assert offer["deadline_iso"] == "2027-01-15T23:59:00Z"
    assert offer["closing_soon"] is False
    assert "Open to everyone, free to enter." in offer["lines"]


def test_window_guard_refuses_early_and_late(tmp_path):
    pages = _pages(tmp_path)
    for now in (datetime(2026, 12, 28, 17, 59,
                         tzinfo=timezone.utc),
                datetime(2026, 12, 31, 18, 1,
                         tzinfo=timezone.utc)):
        try:
            blind_pages.run(now=now, pages_dir=pages,
                            stamps_path=tmp_path / "s.json",
                            model_fn=_model)
            raise AssertionError("ran outside the window")
        except SystemExit:
            pass


def test_run_once_stamps_pending_key(tmp_path):
    pages = _pages(tmp_path)
    out = blind_pages.run(now=INSIDE, pages_dir=pages,
                          stamps_path=tmp_path / "s.json",
                          model_fn=_model)
    assert out["stamps_published"] == 40
    assert out["sealed_key_sha256"] == \
        blind_pages.SEALED_KEY_SHA256
    for offer in out["blind_ledger"]:
        assert set(offer["calls"]) == {
            "greedy", "careful", "skeptic", "skeptic_model"}
        for call in offer["calls"].values():
            assert call["grade"] == "pending_key"
    try:
        blind_pages.run(now=INSIDE, pages_dir=pages,
                        stamps_path=tmp_path / "s.json",
                        model_fn=_model)
        raise AssertionError("ran twice")
    except SystemExit:
        pass


def test_grade_checks_sealed_hash(tmp_path, monkeypatch):
    pages = _pages(tmp_path)
    blind_pages.run(now=INSIDE, pages_dir=pages,
                    stamps_path=tmp_path / "s.json",
                    model_fn=_model)
    answers = {"bt-%06d" % i: "CHASE" for i in range(10)}
    key = tmp_path / "key.json"
    key.write_text(json.dumps(answers))
    monkeypatch.setattr(blind_grade, "SEALED_KEY_SHA256",
                        blind_grade.key_hash(answers))
    out = blind_grade.grade(stamps_path=tmp_path / "s.json",
                            key_path=key,
                            results_path=tmp_path / "r.json",
                            table_path=tmp_path / "r.md")
    assert out["counts"]["skeptic"]["correct"] == 10
    assert out["counts"]["skeptic"]["score"] == 30
    assert (tmp_path / "r.md").exists()
