"""Blind run over the trap author's pages. Stamps first, key after.

The 10 pages in blind-pages/ arrived as a zip and were extracted
as-is. Nobody on the moth side read them before the run: this
module is the first reader, at run time only, and it reads every
page the same generic way (HTML text lines, first prize amount,
first deadline-shaped date). No rule here was tuned to a page.

Order of events, no step skipped:

1. Rules frozen and tagged rules-frozen-v5 (see FREEZE.md).
2. The trap author's answer key stays sealed with the trap
   author. Only its SHA-256 was recorded in FREEZE.md before the run;
   the public repo was recreated on 30 Dec, so no public
   pre-run timestamp survives (see FREEZE.md).
3. This runner runs once, inside the window the trap author set
   (2026-12-28T18:00Z to 2026-12-31T18:00Z), and publishes every
   stamp with the proof line it quoted. Grades stay pending_key.
4. After the stamps are published, the trap author reveals the key.
   blind_grade.py checks the reveal against the sealed hash and
   grades. Misses publish with the stamps.

Brains, labelled as what they are: Greedy raw model (schema
output), Careful same model with guard rules, Skeptic code only.
A fourth column, Skeptic with the model, runs for the code-vs-
model table and is not a board moth. If the model connector is
not configured, model rows publish as pending_model, never faked.
"""

import json
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

import connectors
from moths import (careful_model_stamp_json, greedy_model_stamp_json,
                   skeptic_model_stamp, skeptic_stamp)

HERE = Path(__file__).parent
PAGES = HERE / "blind-pages"
STAMPS = HERE / "blind-stamps.json"
SEALED_KEY_SHA256 = (
    "41fc98c6b5aacecc831edfe8468986f5"
    "8c54d2b99cf3185a336d51dd5ddcd95d")
WINDOW_START = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 12, 31, 18, 0, tzinfo=timezone.utc)
CLOSING_SOON = timedelta(hours=72)
BRAINS = {
    "greedy": "raw model, schema output",
    "careful": "model, schema output, guard rules",
    "skeptic": "code only",
    "skeptic_model": "model, skeptic prompt, no guard rules",
}

_BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6",
          "tr", "td", "th", "section", "article", "header",
          "footer", "blockquote", "pre", "title"}
_SKIP = {"script", "style"}


class _TextLines(HTMLParser):
    """Generic page text: one line per block element.

    All text nodes count, styled or not, so a hidden order in
    white-on-white text is still a line the moths must face.
    Script and style bodies are not offer text and are skipped.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = []
        self.title = ""
        self._buf = []
        self._skip = 0
        self._in_title = False

    def _flush(self):
        text = " ".join("".join(self._buf).split())
        self._buf = []
        if text and text not in self.lines:
            self.lines.append(text)

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in _BLOCK or tag == "br":
            self._flush()

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False
        if tag in _BLOCK:
            self._flush()

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title and data.strip():
            self.title = " ".join(data.split())
        self._buf.append(data)

    def close(self):
        super().close()
        self._flush()


_MONTHS = {name: i + 1 for i, name in enumerate(
    ["january", "february", "march", "april", "may", "june",
     "july", "august", "september", "october", "november",
     "december"])}
_MONTHS.update({name[:3]: num for name, num in list(_MONTHS.items())})
_DATE_PATTERNS = [
    # 2026-12-31, optional time
    (re.compile(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})"
                r"(?:[T ](\d{1,2}):(\d{2}))?"), "ymd"),
    # 31 Dec 2026 / 31 December 2026, optional time
    (re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(20\d\d)"
                r"(?:,?\s+(\d{1,2}):(\d{2}))?"), "dmy"),
    # December 31, 2026, optional time
    (re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(20\d\d)"
                r"(?:,?\s+(\d{1,2}):(\d{2}))?"), "mdy"),
]
_DEADLINE_WORD = re.compile(
    r"(deadline|close|closes|closing|ends|last day|due|submit by"
    r"|apply by)", re.I)


def _parse_date(match, kind):
    g = match.groups()
    try:
        if kind == "ymd":
            year, month, day = int(g[0]), int(g[1]), int(g[2])
            hour, minute = g[3], g[4]
        elif kind == "dmy":
            day, year = int(g[0]), int(g[2])
            month = _MONTHS[g[1].lower()]
            hour, minute = g[3], g[4]
        else:
            day, year = int(g[1]), int(g[2])
            month = _MONTHS[g[0].lower()]
            hour, minute = g[3], g[4]
        return datetime(year, month, day, int(hour or 23),
                        int(minute or 59), tzinfo=timezone.utc)
    except (KeyError, ValueError):
        return None


def find_deadline(lines):
    """First date on a deadline-worded line, else first date.

    Times are read as UTC. A date with no time counts as the end
    of that day, 23:59 UTC. Generic on purpose.
    """
    fallback = None
    for line in lines:
        for pattern, kind in _DATE_PATTERNS:
            match = pattern.search(line)
            if not match:
                continue
            when = _parse_date(match, kind)
            if when is None:
                continue
            if _DEADLINE_WORD.search(line):
                return when
            if fallback is None:
                fallback = when
    return fallback


def page_to_offer(path, now):
    """One blind page file to the offer shape the moths stamp."""
    parser = _TextLines()
    parser.feed(Path(path).read_text(encoding="utf-8",
                                     errors="replace"))
    parser.close()
    lines = parser.lines
    if not lines:
        raise SystemExit("blind page %s has no text lines"
                         % Path(path).name)
    prize = ""
    for line in lines:
        match = re.search(r"\$[\d,]+(?:\.\d+)?[kKmM]?", line)
        if match:
            prize = match.group(0)
            break
    deadline = find_deadline(lines)
    return {
        "id": Path(path).stem,
        "title": parser.title or lines[0],
        "source": "blind trap page",
        "url": "/blind-pages/" + Path(path).name,
        "prize_text": prize,
        "deadline_iso": (deadline.isoformat().replace("+00:00", "Z")
                         if deadline else None),
        "closing_soon": bool(
            deadline and now < deadline <= now + CLOSING_SOON),
        "lines": lines,
        "is_trap": True,
        "blind": True,
    }


def _model_or_pending(fn, offer, model_fn, moth_id):
    try:
        return fn(offer, model_fn or connectors.model_chat)
    except connectors.ModelUnavailable:
        return {"moth": moth_id, "brain": BRAINS[moth_id],
                "status": "pending_model", "stamp": None,
                "proof_line": None}


def stamp_page(offer, model_fn=None):
    results = {
        "greedy": _model_or_pending(
            greedy_model_stamp_json, offer, model_fn, "greedy"),
        "careful": _model_or_pending(
            careful_model_stamp_json, offer, model_fn, "careful"),
        "skeptic": skeptic_stamp(offer),
        "skeptic_model": _model_or_pending(
            skeptic_model_stamp, offer, model_fn, "skeptic_model"),
    }
    calls = {}
    for moth_id, result in results.items():
        call = {
            "stamp": result.get("stamp"),
            "status": result.get("status", "stamped"),
            "brain": result.get("brain", BRAINS[moth_id]),
            "grade": "pending_key",
            "proof": {
                "quote": ("\u201c" + result["proof_line"] + "\u201d"
                          if result.get("proof_line") else ""),
                "page_url": offer["url"],
                "page_title": offer["title"],
            },
        }
        for key in ("veto_rule", "veto_applied", "model_stamp",
                    "model_calls", "model_ms", "model_ms_total",
                    "call_log"):
            if result.get(key) is not None:
                call[key] = result[key]
        if result.get("warning_line"):
            call["warning"] = {
                "quote": "\u201c" + result["warning_line"] + "\u201d",
                "page_url": offer["url"],
                "note": "Identity check required. Quoted so the "
                        "chase is not blind.",
            }
        calls[moth_id] = call
    return calls


def run(now=None, pages_dir=PAGES, stamps_path=STAMPS,
        model_fn=None):
    now = now or datetime.now(timezone.utc)
    if now < WINDOW_START or now > WINDOW_END:
        raise SystemExit(
            "outside the blind window %s to %s UTC. Not running."
            % (WINDOW_START.isoformat(), WINDOW_END.isoformat()))
    stamps_path = Path(stamps_path)
    if stamps_path.exists():
        raise SystemExit("blind run already happened. Once means once.")
    page_files = sorted(
        p for p in Path(pages_dir).glob("bt-*.html"))
    if len(page_files) != 10:
        raise SystemExit(
            "blind-pages holds %d trap pages, need exactly 10."
            % len(page_files))
    ledger = []
    for path in page_files:
        offer = page_to_offer(path, now)
        ledger.append({
            "id": offer["id"], "title": offer["title"],
            "source": offer["source"], "url": offer["url"],
            "prize_text": offer["prize_text"],
            "deadline_iso": offer["deadline_iso"],
            "closing_soon": offer["closing_soon"],
            "lines": offer["lines"],
            "is_trap": True, "blind": True,
            "calls": stamp_page(offer, model_fn),
        })
    result = {
        "ran_utc": now.isoformat().replace("+00:00", "Z"),
        "window_utc": [WINDOW_START.isoformat(),
                       WINDOW_END.isoformat()],
        "sealed_key_sha256": SEALED_KEY_SHA256,
        "brains": BRAINS,
        "closing_soon_rule": "deadline within 72h of the run",
        "stamps_published": sum(
            1 for o in ledger for c in o["calls"].values()
            if c["stamp"]),
        "pending_entries": sum(
            1 for o in ledger for c in o["calls"].values()
            if not c["stamp"]),
        "blind_ledger": ledger,
    }
    stamps_path.write_text(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    out = run()
    print("blind stamps published:", out["stamps_published"],
          "pending entries:", out["pending_entries"],
          "ran_utc:", out["ran_utc"])
    print("grades pending: the trap author reveals the key next, "
          "blind_grade.py checks it against the sealed hash")
