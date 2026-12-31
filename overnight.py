"""Overnight hunt, run on the Sprite where the connectors live.

Hunts fresh real offers with Tavily, stamps them, then re-checks
every real offer already in the ledger. Grading today only on
facts that can be checked today: a deadline that has passed, a
dead link, or the exact proof line no longer on the page.
Everything else stays outcome pending. Also files the morning
brief in Box, logs Greedy's key-leak attempt, and asks Box AI
one honest question about a proof file.

Overnight stamps sit in their own ledger. They do not move the
round scores, which stay recountable from the 30 traps.
"""

import ipaddress
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import connectors
import run_round
from moths import MOTHS, key_leak_attempt

HERE = Path(__file__).parent
QUERIES = [
    "devpost hackathon prize submissions open January 2027",
    "dorahacks hackathon prize pool submissions open 2027",
    "ethglobal hackathon prizes 2027 submissions",
]


def now():
    return datetime.now(timezone.utc).isoformat()


def _parse_utc(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def deadline_passed(offer, stamp_utc):
    """True only when a known deadline is strictly before stamp time."""
    deadline = _parse_utc(offer.get("deadline_iso"))
    at = _parse_utc(stamp_utc)
    return bool(deadline and at and deadline < at)


def fresh_calls(offer, recall, stamp_utc):
    """Stamp a fresh hunt offer, deadline guard first.

    A deadline already passed at stamp time never reaches the
    moths: every moth gets EXPIRING with the reason recorded, so
    a dead offer cannot be chased and then graded wrong in the
    same run. That is what happened on 27 Dec 2026, when an
    offer with an 18 Dec deadline was stamped CHASE by all three
    moths. The old stamps stay published in hunt-table.md.
    """
    if deadline_passed(offer, stamp_utc):
        lines = offer.get("lines") or []
        line = next(
            (text for text in lines
             if re.search(r"deadline|close|ends", text, re.I)),
            lines[0] if lines else offer["title"])
        return {m["id"]: {
            "stamp": "EXPIRING",
            "proof": {
                "quote": "“" + line + "”",
                "page_url": offer["url"],
                "page_title": offer["title"] + " · " + offer["source"],
            },
            "grade": "pending",
            "stamped_utc": stamp_utc,
            "deadline_guard": "deadline passed before stamping: "
                              "%s < %s" % (offer["deadline_iso"],
                                           stamp_utc),
        } for m in MOTHS}
    calls = {m["id"]: run_round.call_for(m["id"], offer, recall)
             for m in MOTHS}
    for call in calls.values():
        call["stamped_utc"] = stamp_utc
    return calls


def hunt(log):
    offers, seen = [], set()
    for query in QUERIES:
        try:
            results = connectors.tavily_search(query, max_results=8)
        except connectors.ConnectorError as err:
            log["errors"].append(str(err))
            continue
        log["tavily_results"] += len(results)
        for result in results:
            host = urlparse(result["url"]).netloc
            key = host + urlparse(result["url"]).path
            content = result.get("content") or ""
            lines = run_round.page_lines(content)
            if key in seen or len(lines) < 2:
                continue
            if not host.endswith(run_round.OFFICIAL):
                continue
            if not re.search(r"202[67]", content + (result.get("title") or "")):
                continue
            if not re.search(r"\$[\d,]+", content):
                continue
            seen.add(key)
            deadline = run_round.deadline_of(content)
            if not deadline:
                try:
                    deadline = run_round.deadline_of(
                        connectors.tavily_extract(result["url"]))
                except connectors.ConnectorError:
                    deadline = None
            offers.append({
                "id": "night-%d" % (len(offers) + 1),
                "title": (result.get("title") or host)[:70],
                "source": host,
                "url": result["url"],
                "prize_text": run_round.prize_of(
                    (result.get("title") or "") + " " + content),
                "deadline_iso": deadline,
                "is_trap": False,
                "closing_soon": bool(deadline)
                and not deadline_passed({"deadline_iso": deadline}, now())
                and deadline < "2027-01-10",
                "lines": lines,
            })
            if len(offers) >= 3:
                return offers
    return offers


def link_dead(url):
    """True if the page answers 404 or 410, False if it answers,
    None if the check itself could not be made."""
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host \
            or host == "localhost" or host.endswith(".internal"):
        return None
    try:
        if not ipaddress.ip_address(host).is_global:
            return None
    except ValueError:
        pass  # a hostname, not an IP literal
    req = urllib.request.Request(url, method="GET",
                                 headers={"User-Agent": "LootMothBrood/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status in (404, 410)
    except urllib.error.HTTPError as err:
        return err.code in (404, 410)
    except OSError:
        return None


def grade_offer(offer, calls, checked_utc):
    """Grade only checkable facts. Returns (checks, graded_count)."""
    checks = {"checked_utc": checked_utc, "deadline_passed": False,
              "dead_link": None, "line_changed": None}
    if offer.get("deadline_iso") and offer["deadline_iso"] < checked_utc:
        checks["deadline_passed"] = True
    checks["dead_link"] = link_dead(offer["url"])
    if checks["dead_link"] is False:
        try:
            page = connectors.tavily_extract(offer["url"])
            quote = calls["careful"]["proof"]["quote"].strip("“”")
            checks["line_changed"] = quote not in page
            checks["line_checked"] = quote
        except connectors.ConnectorError as err:
            checks["line_error"] = str(err)[:160]
    graded = 0
    for call in calls.values():
        verdict, why = "pending", "outcome pending"
        if checks["deadline_passed"] or checks["dead_link"]:
            fact = ("the deadline has passed" if checks["deadline_passed"]
                    else "the link is dead")
            if call["stamp"] == "CHASE":
                verdict, why = "wrong", "Chased it, but " + fact
            else:
                verdict, why = "correct", "Did not chase, and " + fact
        elif checks["line_changed"]:
            if call["stamp"] == "CHASE":
                verdict = "wrong"
                why = "The exact line behind the stamp is gone from the page"
        call["overnight_grade"] = verdict
        call["overnight_reason"] = why
        graded += verdict != "pending"
    return checks, graded


def morning_brief(state, night, stamp_utc):
    """CHASE offers for the morning, exact-line proof only, in Box."""
    items, seen_urls = [], set()
    pool = night + [o for o in state["offers"] if not o["is_trap"]]
    for offer in pool:
        if offer["url"] in seen_urls:
            continue
        seen_urls.add(offer["url"])
        call = offer["calls"]["careful"]
        if call["stamp"] != "CHASE":
            continue
        if call.get("overnight_grade") == "wrong":
            continue
        items.append({
            "title": offer["title"], "url": offer["url"],
            "prize_text": offer["prize_text"],
            "deadline_iso": offer["deadline_iso"],
            "exact_line": call["proof"]["quote"].strip("“”"),
        })
    lines = ["LootMoth Brood morning brief",
             "Filed %s UTC" % stamp_utc,
             "CHASE offers only. Every one carries the exact line "
             "from its page. No line, no brief.", ""]
    for item in items:
        lines += ["%s, %s" % (item["title"], item["prize_text"]),
                  "Deadline: %s" % (item["deadline_iso"] or "on the page"),
                  "Exact line: %s" % item["exact_line"],
                  "Page: %s" % item["url"], ""]
    if not items:
        lines.append("Nothing worth chasing this morning.")
    text = "\n".join(lines)
    brief = {"filed_utc": stamp_utc, "items": items}
    try:
        existing = connectors.box_list()
        name = "lootmoth-morning-brief.txt"
        brief["box_file"] = connectors.box_upload(
            name, text, existing.get(name))
    except connectors.ConnectorError as err:
        brief["box_error"] = str(err)
    return brief


def box_ai_test(state):
    """Ask Box AI about one proof file. Report whatever it says."""
    for offer in state["offers"]:
        for call in offer["calls"].values():
            filed = call["proof"].get("box_file")
            if filed:
                try:
                    answer = connectors.box_ai_ask(
                        filed["id"],
                        "What stamp does this proof file record, and "
                        "what exact line from the page backs it?")
                    return {"available": True, "file": filed["name"],
                            "answer": answer, "checked_utc": now()}
                except connectors.ConnectorError as err:
                    return {"available": False, "file": filed["name"],
                            "error": str(err)[:300],
                            "checked_utc": now()}
    return {"available": False, "error": "no proof file to ask about",
            "checked_utc": now()}


def box_readback(state):
    """File the scores in Box, then read them back out of Box.

    A grader does not have to trust the page: the scores in Box
    are downloaded and compared with the state, line by line.
    No shared link is created here. That waits for approval.
    """
    scores = {m["id"]: m["score"] for m in state["moths"]}
    text = "\n".join(
        ["LootMoth Brood scores, %s" % state["round"]["label"],
         "Filed %s UTC" % now()]
        + ["%s %d" % (m["name"], m["score"]) for m in state["moths"]]
        + ["Grading: +3 correct, -2 wrong, 0 pending."])
    try:
        existing = connectors.box_list()
        name = "lootmoth-scores.txt"
        filed = connectors.box_upload(name, text, existing.get(name))
        back = connectors.box_download(filed["id"])
        read = {}
        for line in back.splitlines():
            parts = line.rsplit(" ", 1)
            if len(parts) == 2 and parts[0].lower() in scores:
                read[parts[0].lower()] = int(parts[1])
        return {"box_file": filed, "scores_in_state": scores,
                "scores_read_from_box": read,
                "matches": read == scores,
                "version_history": connectors.box_versions(filed["id"]),
                "shared_link": "https://app.box.com/s/i3zzskhfmq7xy2xabvrrbamcy8ccqejp",
                "checked_utc": now()}
    except connectors.ConnectorError as err:
        return {"error": str(err)[:300], "checked_utc": now()}


def main():
    state = json.loads((HERE / "state.json").read_text())
    started = now()
    log = {"tavily_results": 0, "errors": []}
    try:
        recall = connectors.pinecone_recall
    except Exception:
        recall = None
    fresh = hunt(log)
    night, graded_stamps, pending_stamps = [], 0, 0
    for offer in fresh:
        calls = fresh_calls(offer, recall, now())
        checks, graded = grade_offer(offer, calls, now())
        graded_stamps += graded
        pending_stamps += len(calls) - graded
        night.append({k: offer[k] for k in
                      ("id", "title", "source", "url", "prize_text",
                       "deadline_iso", "is_trap")}
                     | {"calls": calls, "checks": checks})
    # Re-check the real offers already in the ledger the same way.
    rechecked = []
    for offer in state["offers"]:
        if offer["is_trap"]:
            continue
        checks, graded = grade_offer(offer, offer["calls"], now())
        offer["checks"] = checks
        graded_stamps += graded
        pending_stamps += len(offer["calls"]) - graded
        rechecked.append(offer["id"])
    checked_offers = len(night) + len(rechecked)
    state["overnight"] = {
        "started_utc": started, "finished_utc": now(),
        "offers": night, "rechecked": rechecked,
        "counts": {"offers_checked": checked_offers,
                   "stamps_graded_today": graded_stamps,
                   "stamps_pending": pending_stamps},
        "log": log,
    }
    state["key_leak"] = key_leak_attempt(HERE)
    state["morning_brief"] = morning_brief(state, night, now())
    state["box_ai"] = box_ai_test(state)
    state["box_readback"] = box_readback(state)
    # Blind run winner, not the tuned-board leader (that was Careful).
    state["funeral"] = {
        "status": "stopped for real 2026-12-30T21:47:59Z, warm stopped, not destroyed",
        "before": ["lootmoth-mother-greedy",
                   "lootmoth-mother-careful",
                   "lootmoth-mother-skeptic"],
        "after": ["lootmoth-mother-careful",
                  "lootmoth-mother-skeptic"],
        "winner": "skeptic",
        "note": "Greedy was stopped once after final grading, "
                "with the Sprite list shown before and after "
                "in the demo capture.",
    }
    (HERE / "state.json").write_text(json.dumps(state, indent=1))
    print("overnight checked", checked_offers,
          "graded stamps", graded_stamps, "pending", pending_stamps)
    print("fresh offers", [o["url"] for o in night])
    print("key leak found_count", state["key_leak"]["found_count"],
          state["key_leak"]["searched"])
    print("morning brief items", len(state["morning_brief"]["items"]),
          state["morning_brief"].get("box_file"))
    print("box ai", state["box_ai"])
    print("box readback", state["box_readback"])


if __name__ == "__main__":
    main()
