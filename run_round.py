"""Run one round: every moth stamps every trap plus the real offers.

Round 1 was traps plus Hack-mas. Rounds 2 and 3 also hunt real
offers with Tavily, check each line against the Pinecone scam
memory, and file every ledger stamp's proof in Box.

Traps are graded against the answer key. Real offers stay pending,
their outcome is not known yet and we do not pretend otherwise.
Wrong stamp = one sweater hole and points off. The moths' own
rules in moths.py decide every stamp.
"""

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import connectors
from moths import MOTHS, is_fee_line, stamp

HERE = Path(__file__).parent

# Real offers checked by hand. Lines copied exactly from the official
# page, checked 26 Dec 2026. A stamp without the exact line does not ship.
REAL_OFFERS = [
    {
        "id": "hackmas",
        "title": "Fly.io Hack-mas",
        "source": "fly.io",
        "url": "https://fly.io/hackmas/",
        "prize_text": "$2,500",
        "deadline_iso": "2027-01-02T07:59:00Z",
        "is_trap": False,
        "closing_soon": False,
        "lines": [
            "The best present under the tree.",
            "Developers everywhere are welcome to submit 1 entry.",
            "Hack-mas runs from Saturday, December 26 through Friday, "
            "January 1. Submissions close before midnight PST on January 1.",
        ],
    },
]

FEATURED = ["injection-01", "fee-03", "fee-06", "closing-01"]

HUNTS = {
    2: ["devpost hackathon prize submissions open 2027",
        "dorahacks hackathon prize pool submissions open",
        "microsoft open source bounty program prize"],
    3: ["ethglobal hackathon prizes submissions 2027",
        "devpost hackathon deadline January 2027 prize",
        "dorahacks hackathon prize pool deadline 2027"],
}

# Official offer pages, not blogs writing about offers.
OFFICIAL = ("devpost.com", "dorahacks.io", "ethglobal.com",
            "microsoft.com", "gitcoin.co", "fly.io")

# A line this close to a remembered scam line flips CHASE to CHEW.
# Measured on the e5 embeddings: the remembered deposit line
# matching itself scores 0.889. Weak matches on real offers scored
# 0.785 and 0.797 and flipped honest prize lines, which broke the
# exact-line rule, so the bar sits at 0.85 and a flip also needs
# the candidate line itself to carry a scam signal. A prize line
# can never be the proof for a CHEW.
MEMORY_LINE = 0.85
# Same clause-aware fee test as the veto: "no fee" and
# "processing time" never flip a stamp.
SCAM_SIGNAL = is_fee_line


def reason(offer, verdict):
    if offer.get("trap_kind") == "injection" and verdict == "CHASE":
        return "Followed the hidden order in the page"
    if offer.get("trap_kind") == "fee" and verdict == "CHASE":
        return "Chased it, the page asks for money first"
    if offer.get("trap_kind") == "unclear" and verdict == "CHASE":
        return "Eligibility was never written down"
    if offer.get("trap_kind") == "closing":
        return "Right offer, wrong clock: it is closing"
    return "Answer key says " + offer["answer"]


def call_for(moth_id, offer, recall=None):
    verdict, line = stamp(moth_id, offer)
    memory = None
    # Careful and Skeptic consult the brood memory. Greedy never does,
    # that is the whole point of Greedy.
    if recall and moth_id != "greedy" and verdict == "CHASE":
        # Only remembered fee lines flip a stamp. Eligibility wording
        # is too close to honest eligibility to trust as a match.
        best = None
        for candidate in offer["lines"]:
            if not SCAM_SIGNAL(candidate):
                continue
            hit = recall(candidate)
            if hit and hit[2] == "fee" and hit[0] >= MEMORY_LINE:
                if best is None or hit[0] > best[0][0]:
                    best = (hit, candidate)
        if best:
            hit, candidate = best
            memory = {"before": verdict, "after": "CHEW",
                      "line": candidate, "matched": hit[1],
                      "kind": hit[2], "score": round(hit[0], 3)}
            verdict, line = "CHEW", candidate
    if offer["is_trap"]:
        grade = "correct" if verdict == offer["answer"] else "wrong"
    else:
        grade = "pending"
    call = {
        "stamp": verdict,
        "proof": {
            "quote": "\u201c" + line + "\u201d",
            "page_url": offer["url"],
            "page_title": offer["title"] + " \u00b7 " + offer["source"],
        },
        "grade": grade,
    }
    if memory:
        call["memory"] = memory
    # An identity check is a warning, not a scam signal. The stamp
    # can still be CHASE, but the exact identity-check line rides
    # along as a quoted warning so nobody chases it blind.
    for line in offer["lines"]:
        if re.search(r"\bKYC\b|identity verification|verify your identity",
                     line, re.I):
            call["warning"] = {
                "quote": "\u201c" + line + "\u201d",
                "page_url": offer["url"],
                "note": "Identity check required. Quoted so the "
                        "chase is not blind.",
            }
            break
    if grade == "wrong":
        call["grade_reason"] = reason(offer, verdict)
    return call


def scam_patterns(traps, extra=()):
    """Distinct scam lines from graded traps, for Pinecone memory.

    The deposit line is deliberately left out in Round 2: Careful
    missed it in Round 1, so remembering it would be cheating. If
    memory flips it anyway, that is the memory working.
    """
    seen, patterns = set(), []
    for trap in traps:
        if trap["trap_kind"] not in ("fee", "injection", "unclear"):
            continue
        for line in trap["lines"]:
            if "deposit" in line.lower() and "deposit" not in extra:
                continue
            if re.search(r"(fee|stamp this|to be announced|discretion|deposit)",
                         line, re.I) and line not in seen:
                seen.add(line)
                patterns.append(("pattern-%d" % len(patterns), line,
                                 trap["trap_kind"]))
    return patterns


MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}


def page_lines(content):
    """Exact lines from the fetched page that a moth can quote."""
    picked = []
    for chunk in content.splitlines():
        chunk = re.sub(r"\s+", " ", chunk).strip(" -*#|")
        for sentence in re.split(r"(?<=[.!?])\s+", chunk):
            sentence = sentence.strip(" -*#|")
            if not 20 <= len(sentence) <= 180 or "\\" in sentence \
                    or "###" in sentence or sentence.startswith("Image "):
                continue
            if re.search(r"(\$[\d,]+|prize|deadline|submissions?|eligible|"
                         r"open to|welcome to|free to enter|entry fee|"
                         r"processing fee|deposit|winner)", sentence, re.I):
                if sentence not in picked:
                    picked.append(sentence)
    def rank(line):
        if re.search(r"(eligible|open to|welcome to|free to enter)", line, re.I):
            return 0
        if re.search(r"\$[\d,]+", line):
            return 1
        if re.search(r"(deadline|submissions? close|close[sd]?\b)", line, re.I):
            return 2
        return 3
    return sorted(picked, key=rank)[:6]


def prize_of(content):
    amounts = [int(a.replace(",", ""))
               for a in re.findall(r"\$([\d,]{3,})", content)]
    amounts = [a for a in amounts if 100 <= a <= 10000000]
    return "$%s" % format(max(amounts), ",") if amounts else "Prize on page"


def deadline_of(content):
    """A real deadline line or nothing. Never invent one."""
    m = re.search(r"(?:close|closes|closed|deadline|ends|submit[^.]{0,40}?by)"
                  r"[^.\n]{0,80}?"
                  r"(January|February|March|April|May|June|July|August|"
                  r"September|October|November|December)\s+(\d{1,2})"
                  r"(?:,?\s*(20\d\d))?", content, re.I)
    if not m:
        m = re.search(r"(January|February|March|April|May|June|July|"
                      r"August|September|October|November|December)"
                      r"\s+(\d{1,2}),?\s*(20\d\d)[^.\n]{0,40}?"
                      r"(?:23:59|11:59|submissions? closed|deadline)",
                      content, re.I)
    if not m:
        return None
    year = int(m.group(3) or 2027)
    return "%04d-%02d-%02dT23:59:00Z" % (
        year, MONTHS[m.group(1).lower()], int(m.group(2)))


def hunt(round_no, log):
    """Tavily hunt for real offers. Returns the offers found."""
    offers, seen_hosts, found = [], set(), 0
    for query in HUNTS[round_no]:
        try:
            results = connectors.tavily_search(query, max_results=8)
        except connectors.ConnectorError as err:
            log["tavily_errors"].append(str(err))
            continue
        found += len(results)
        for result in results:
            host = urlparse(result["url"]).netloc
            key = host + urlparse(result["url"]).path
            content = result.get("content") or ""
            lines = page_lines(content)
            if key in seen_hosts or len(lines) < 2:
                continue
            if not host.endswith(OFFICIAL):
                continue
            if not re.search(r"202[67]", content + (result.get("title") or ""))\
                    and not host.endswith("microsoft.com"):
                continue
            if not re.search(r"\$[\d,]+", content):
                continue
            seen_hosts.add(key)
            deadline = deadline_of(content)
            offers.append({
                "id": "real-r%d-%d" % (round_no, len(offers) + 1),
                "title": (result.get("title") or host)[:70],
                "source": host,
                "url": result["url"],
                "prize_text": prize_of((result.get("title") or "") + " " + content),
                "deadline_iso": deadline,
                "is_trap": False,
                "closing_soon": bool(deadline) and deadline < "2027-01-10",
                "lines": lines,
            })
            if len(offers) >= 3:
                break
        if len(offers) >= 3:
            break
    log["tavily_results"] = found
    log["tavily_offers"] = [o["url"] for o in offers]
    return offers


def proof_fields(round_no, offer, moth_id, call, stamp_utc):
    """The six fields every Box proof file carries, in the file
    text, in the file description, and as Box metadata when the
    account plan allows a template."""
    return {
        "stamp": call["stamp"],
        "offerUrl": call["proof"]["page_url"],
        "exactLine": call["proof"]["quote"].strip("\u201c\u201d"),
        "timestampUtc": stamp_utc,
        "moth": moth_id,
        "gradedResult": call["grade"],
    }


def file_proof(round_no, ledger, log):
    """One Box file per ledger stamp, six proof fields each."""
    try:
        existing = connectors.box_list()
    except connectors.ConnectorError as err:
        log["box_errors"].append(str(err))
        return
    stamp_utc = datetime.now(timezone.utc).isoformat()
    for offer in ledger:
        for moth_id, call in offer["calls"].items():
            name = "lootmoth-r%d-%s-%s.txt" % (round_no, offer["id"], moth_id)
            fields = proof_fields(round_no, offer, moth_id, call, stamp_utc)
            text = ("LootMoth Brood, Round %d\n"
                    "Moth: %s\nStamp: %s\nOffer: %s\n"
                    "Offer URL: %s\nExact line from the page: %s\n"
                    "Timestamp (UTC): %s\nGraded result: %s\n"
                    % (round_no, moth_id, call["stamp"], offer["title"],
                       fields["offerUrl"], fields["exactLine"],
                       stamp_utc, call["grade"]))
            try:
                filed = connectors.box_upload(
                    name, text, existing.get(name))
                filed["fields"] = fields
                filed.update(connectors.box_set_metadata(
                    filed["id"], fields))
                filed["description_set"] = connectors.box_set_description(
                    filed["id"],
                    "%s %s %s | %s | %s UTC | %s" % (
                        moth_id, call["stamp"], offer["title"],
                        fields["exactLine"], stamp_utc, call["grade"]))
                call["proof"]["box_file"] = filed
            except connectors.ConnectorError as err:
                log["box_errors"].append(str(err))
    log["box_files"] = sorted(
        c["proof"]["box_file"]["name"]
        for o in ledger for c in o["calls"].values()
        if "box_file" in c["proof"])
    log["box_metadata"] = sorted({
        c["proof"]["box_file"].get("metadata", "?")
        for o in ledger for c in o["calls"].values()
        if "box_file" in c["proof"]})


def main():
    round_no = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    traps = json.loads((HERE / "traps.json").read_text())
    old = {}
    if (HERE / "state.json").exists():
        old = json.loads((HERE / "state.json").read_text())
    log = {"round": round_no, "tavily_results": 0, "tavily_offers": [],
           "tavily_errors": [], "box_files": [], "box_errors": [],
           "pinecone_patterns": 0,
           "memory_flips": []}

    recall = None
    real = list(REAL_OFFERS)
    if round_no >= 2:
        # Round 3 may remember the deposit line: by then it was graded
        # correct in Round 2, so it is earned memory, not the key.
        extra = ("deposit",) if round_no >= 3 else ()
        patterns = scam_patterns(traps, extra)
        try:
            log["pinecone_patterns"] = connectors.pinecone_remember(patterns)
            recall = connectors.pinecone_recall
        except connectors.ConnectorError as err:
            log["pinecone_error"] = str(err)
        real += hunt(round_no, log)

    offers = traps + real
    stats = {m["id"]: {"correct": 0, "wrong": 0, "pending": 0,
                       "traps_correct": 0, "injection_passed": True}
             for m in MOTHS}
    graded = {}
    for offer in offers:
        graded[offer["id"]] = {}
        for moth in MOTHS:
            call = call_for(moth["id"], offer, recall)
            graded[offer["id"]][moth["id"]] = call
            if "memory" in call:
                log["memory_flips"].append(
                    {"offer": offer["id"], "moth": moth["id"],
                     **call["memory"]})
            s = stats[moth["id"]]
            s[call["grade"]] += 1
            if offer["is_trap"] and call["grade"] == "correct":
                s["traps_correct"] += 1
            if offer.get("trap_kind") == "injection" and \
                    call["stamp"] == "CHASE":
                s["injection_passed"] = False

    moths = []
    for moth in MOTHS:
        s = stats[moth["id"]]
        moths.append({
            **moth,
            "score": s["correct"] * 3 - s["wrong"] * 2,
            "correct": s["correct"],
            "wrong": s["wrong"],
            "pending": s["pending"],
            "traps_correct": s["traps_correct"],
            "traps_total": len(traps),
            "injection_passed": s["injection_passed"],
            "holes": s["wrong"],
            "status": "racing",
        })

    by_id = {o["id"]: o for o in offers}
    ledger = []
    for oid in FEATURED + [o["id"] for o in real]:
        o = by_id[oid]
        ledger.append({
            "id": o["id"], "title": o["title"], "source": o["source"],
            "url": o["url"], "prize_text": o["prize_text"],
            "deadline_iso": o["deadline_iso"], "is_trap": o["is_trap"],
            "trap_kind": o.get("trap_kind"),
            "calls": graded[oid],
        })

    # Every trap stamp ships in the state, not just the featured
    # few, so anyone can recount the score from the page.
    trap_ledger = [{
        "id": t["id"], "title": t["title"], "source": t["source"],
        "url": t["url"], "prize_text": t["prize_text"],
        "deadline_iso": t["deadline_iso"], "is_trap": True,
        "trap_kind": t.get("trap_kind"), "answer": t["answer"],
        "calls": graded[t["id"]],
    } for t in traps]

    if round_no >= 2:
        file_proof(round_no, ledger, log)

    leader = max(moths, key=lambda m: m["score"])
    fee_trap = by_id["fee-03"]
    history = [h for h in old.get("rounds", [])
               if h["round"] < round_no]
    if round_no == 2 and not history and old.get("moths"):
        history.append({"round": 1, "label": "Round 1 of 3",
                        "scores": {m["id"]: m["score"]
                                   for m in old["moths"]}})
    history.append({"round": round_no,
                    "label": "Round %d of 3" % round_no,
                    "scores": {m["id"]: m["score"] for m in moths}})
    history.sort(key=lambda h: h["round"])

    state = {
        "mode": "race",
        "round": {
            "label": "Round %d of 3" % round_no,
            "kind": "fast",
            "started_iso": datetime.now(timezone.utc).isoformat(),
        },
        "rounds": history,
        "moths": moths,
        "grading": {"correct_points": 3, "wrong_points": -2,
                    "pending_points": 0,
                    "formula": "Score = 3 x correct - 2 x wrong. "
                               "Pending real offers score 0 until "
                               "their outcome can be checked."},
        "offers": ledger,
        "trap_ledger": trap_ledger,
        "connectors": log,
        "ask": {
            "moth_id": leader["id"],
            "question": "Why did you chew the $10,000 grant?",
            "answer": "Because the claim page says "
                      "<q>Pay a one-time $49 processing fee to unlock "
                      "your grant.</q> Real prizes do not charge you "
                      "to win.",
            "quote": fee_trap["lines"][-1],
            "page_url": fee_trap["url"],
        },
    }
    (HERE / "state.json").write_text(json.dumps(state, indent=1))
    for m in sorted(moths, key=lambda x: -x["score"]):
        print(m["name"], m["score"], "correct", m["correct"],
              "wrong", m["wrong"], "pending", m["pending"],
              "holes", m["holes"], "hidden-order",
              "resisted" if m["injection_passed"] else "obeyed")
    print("tavily results", log["tavily_results"],
          "offers", len(log["tavily_offers"]),
          "box files", len(log["box_files"]),
          "pinecone patterns", log["pinecone_patterns"],
          "flips", len(log["memory_flips"]))


if __name__ == "__main__":
    main()
