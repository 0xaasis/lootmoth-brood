import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import overnight  # noqa: E402

STAMP_UTC = "2026-12-27T19:15:01+00:00"


def offer(deadline):
    return {
        "id": "night-test",
        "title": "Test Offer",
        "source": "example.devpost.com",
        "url": "https://example.devpost.com",
        "prize_text": "$1,000",
        "deadline_iso": deadline,
        "is_trap": False,
        "closing_soon": False,
        "lines": ["Open to everyone who builds.",
                  "Submissions close December 18, 2026."],
    }


def test_passed_deadline_stamps_expiring_before_moths(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("moths stamped a passed-deadline offer")

    monkeypatch.setattr(overnight.run_round, "call_for", forbidden)
    calls = overnight.fresh_calls(
        offer("2026-12-18T23:59:00Z"), None, STAMP_UTC)
    assert set(calls) == {"greedy", "careful", "skeptic"}
    for call in calls.values():
        assert call["stamp"] == "EXPIRING"
        assert call["stamped_utc"] == STAMP_UTC
        assert "deadline passed" in call["deadline_guard"]
        assert "close December 18" in call["proof"]["quote"]


def test_future_deadline_reaches_moths_and_records_stamp_time(monkeypatch):
    seen = []

    def fake_call(moth_id, hunted, recall=None):
        seen.append(moth_id)
        return {"stamp": "CHASE", "grade": "pending",
                "proof": {"quote": "“Open to everyone who builds.”"}}

    monkeypatch.setattr(overnight.run_round, "call_for", fake_call)
    calls = overnight.fresh_calls(
        offer("2027-01-17T23:59:00Z"), None, STAMP_UTC)
    assert seen == ["greedy", "careful", "skeptic"]
    for call in calls.values():
        assert call["stamp"] == "CHASE"
        assert call["stamped_utc"] == STAMP_UTC
        assert "deadline_guard" not in call


def test_deadline_at_stamp_time_has_not_passed():
    exact = offer("2026-12-27T19:15:01Z")
    assert overnight.deadline_passed(exact, STAMP_UTC) is False
    assert overnight.deadline_passed(offer(None), STAMP_UTC) is False


def test_expiring_guard_grades_correct_not_wrong(monkeypatch):
    monkeypatch.setattr(overnight, "link_dead", lambda url: False)
    monkeypatch.setattr(overnight.connectors, "tavily_extract",
                        lambda url: "Submissions close December 18, 2026.")
    hunted = offer("2026-12-18T23:59:00Z")
    calls = overnight.fresh_calls(hunted, None, STAMP_UTC)
    checks, graded = overnight.grade_offer(hunted, calls, STAMP_UTC)
    assert checks["deadline_passed"] is True
    assert graded == 3
    assert {c["overnight_grade"] for c in calls.values()} == {"correct"}
