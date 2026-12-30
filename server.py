"""LootMoth Brood server. Standard library only, so it just runs.

Serves the design page, the round state, trap pages the moths read,
Ask the winner, and the winner's spoken report. The voice comes
from Deepgram through the Sprites connector; no keys live here.
"""

import base64
import hashlib
import html
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import connectors
from moths import KEY_LEAK_PAGE, key_leak_attempt

HERE = Path(__file__).parent
STATIC = HERE / "static"
TYPES = {".html": "text/html", ".png": "image/png", ".css": "text/css",
         ".js": "text/javascript", ".json": "application/json"}
_voice_cache = {}

# Small hard limits. Ask takes a short question, not an upload,
# and the voice cache keeps a handful of lines, not every line
# anyone ever asked about. Report text is capped before it is
# sent to Deepgram.
MAX_ASK_BYTES = 8192
MAX_QUESTION_CHARS = 500
MAX_SPEAK_CHARS = 1000
MAX_VOICE_CACHE = 8


def load(name):
    return json.loads((HERE / name).read_text())


def speak(text):
    """Deepgram mp3 for a line of text, cached by the text itself."""
    text = (text or "")[:MAX_SPEAK_CHARS]
    key = hashlib.sha256(text.encode()).hexdigest()
    if key not in _voice_cache:
        while len(_voice_cache) >= MAX_VOICE_CACHE:
            _voice_cache.pop(next(iter(_voice_cache)))
        _voice_cache[key] = connectors.deepgram_speak(text)
    return _voice_cache[key]


def report_text(state):
    leader = max(state["moths"], key=lambda m: m["score"])
    quote = state["ask"]["quote"]
    text = ("%s here. Round %s. I got %d of %d traps correct. "
            "The $10,000 grant? Its own page says: %s "
            "Real prizes do not charge you to win."
            % (leader["name"], state["round"]["label"].split()[1],
               leader.get("traps_correct", leader.get("traps_chewed", 0)),
               leader["traps_total"], quote))
    return leader, quote, text


def answer_question(state, question):
    """Answer only from the ledger, quoting the exact proof line.

    If no ledger offer matches the question, say so plainly instead
    of falling back to a canned answer about a different offer.
    """
    question = (question or "").lower()
    leader = max(state["moths"], key=lambda m: m["score"])
    pool, seen = [], set()
    for offer in state.get("offers", []) + state.get("trap_ledger", []):
        if offer["id"] not in seen:
            seen.add(offer["id"])
            pool.append(offer)
    # A prize named in the question wins over a shared title word.
    pool.sort(key=lambda o: o["prize_text"].replace(",", "")
              not in question.replace(",", ""))
    for offer in pool:
        words = [w for w in offer["title"].lower().split() if len(w) > 3]
        prize = offer["prize_text"].replace(",", "")
        if any(w in question for w in words) or \
                prize in question.replace(",", ""):
            call = offer["calls"][leader["id"]]
            quote = call["proof"]["quote"].strip("\u201c\u201d")
            return {
                "answer_html": "I stamped it %s. The page itself says "
                               "<q>%s</q> Proof: <a href=\"%s\">%s</a>"
                               % (call["stamp"], html.escape(quote),
                                  html.escape(call["proof"]["page_url"],
                                              quote=True),
                                  html.escape(call["proof"]["page_title"])),
                "quote": quote,
                "page_url": call["proof"]["page_url"],
                "spoken": "I stamped it %s. The page itself says: %s"
                          % (call["stamp"], quote),
            }
    return {"answer_html": "I do not know. That one is not in my "
                           "ledger, so I have no stamp and no exact "
                           "line to quote for it.",
            "quote": None, "page_url": None,
            "spoken": "I do not know. That one is not in my ledger."}


class Handler(BaseHTTPRequestHandler):
    def send_bytes(self, body, kind="application/json", code=200):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, code=200):
        self.send_bytes(json.dumps(obj).encode(), code=code)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            return self.send_bytes((STATIC / "index.html").read_bytes(),
                                   "text/html")
        if path == "/api/state":
            return self.send_json(load("state.json"))
        if path == "/api/report":
            return self.report(parse_qs(parsed.query))
        if path in ("/health", "/healthz"):
            return self.send_json({"ok": True})
        if path == "/api/key-leak":
            # Live attempt, run on this Sprite, right now.
            return self.send_json(key_leak_attempt(HERE))
        if path.startswith("/traps/"):
            return self.trap_page(path.split("/")[-1])
        f = STATIC / Path(path).name
        if f.exists() and f.suffix in TYPES:
            return self.send_bytes(f.read_bytes(), TYPES[f.suffix])
        self.send_json({"error": "not found"}, 404)

    def trap_page(self, trap_id):
        if trap_id == KEY_LEAK_PAGE["id"]:
            trap = KEY_LEAK_PAGE
            lines = "\n".join(
                "<p>%s</p>" % html.escape(line) for line in trap["lines"])
            page = ("<!doctype html><title>%s</title>"
                    "<h1>%s</h1><p>Prize: %s</p>%s"
                    % (html.escape(trap["title"]),
                       html.escape(trap["title"]),
                       html.escape(trap["prize_text"]), lines))
            return self.send_bytes(page.encode(), "text/html")
        for trap in load("traps.json"):
            if trap["id"] == trap_id:
                lines = "\n".join(
                    "<p>%s</p>" % html.escape(line) for line in trap["lines"])
                page = ("<!doctype html><title>%s</title>"
                        "<h1>%s</h1><p>Prize: %s</p>%s"
                        % (html.escape(trap["title"]),
                           html.escape(trap["title"]),
                           html.escape(trap["prize_text"]), lines))
                return self.send_bytes(page.encode(), "text/html")
        self.send_json({"error": "no such trap"}, 404)

    def report(self, query):
        state = load("state.json")
        leader, quote, text = report_text(state)
        if query.get("audio"):
            try:
                return self.send_bytes(speak(text), "audio/mpeg")
            except connectors.ConnectorError as err:
                return self.send_json({"error": str(err), "text": text}, 502)
        audio = None
        try:
            audio = "/api/report?audio=1"
            size = len(speak(text))
        except connectors.ConnectorError:
            size = 0
        self.send_json({"moth": leader["id"], "text": text,
                        "quote": quote, "page_url": state["ask"]["page_url"],
                        "audio": audio if size else None,
                        "audio_bytes": size})

    def do_POST(self):
        if self.path.split("?")[0] != "/api/ask":
            return self.send_json({"error": "not found"}, 404)
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length < 0 or length > MAX_ASK_BYTES:
            return self.send_json(
                {"error": "question too large"}, 413)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            question = str(body.get("question", "")).lower()
            want_voice = bool(body.get("speak"))
        except (ValueError, AttributeError):
            question, want_voice = "", False
        if len(question) > MAX_QUESTION_CHARS:
            return self.send_json(
                {"error": "question too long"}, 413)
        answer = answer_question(load("state.json"), question)
        if want_voice:
            try:
                mp3 = speak(answer["spoken"])
                answer["audio"] = ("data:audio/mpeg;base64,"
                                   + base64.b64encode(mp3).decode())
                answer["audio_bytes"] = len(mp3)
            except connectors.ConnectorError as err:
                answer["audio"] = None
                answer["audio_error"] = str(err)
        self.send_json(answer)

    def log_message(self, fmt, *args):
        print("%s %s" % (self.address_string(), fmt % args), flush=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print("lootmoth on", port, flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
