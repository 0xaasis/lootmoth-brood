"""Publish blind-run proof to Box, one file per stamp.

Runs inside a Sprite (Box gateway only answers there). Reads
blind-stamps.json as the harness wrote it; never re-runs stamps.
"""
import json
from datetime import datetime, timezone

import connectors


def main():
    with open("blind-stamps.json") as f:
        data = json.load(f)
    existing = connectors.box_list()
    uploaded = []
    for entry in data["blind_ledger"]:
        for moth, call in entry["calls"].items():
            name = "lootmoth-blind-%s-%s.txt" % (entry["id"], moth)
            proof = call.get("proof") or {}
            text = "\n".join([
                "LootMoth Brood blind stamp",
                "trap: %s" % entry["id"],
                "title: %s" % entry.get("title", ""),
                "moth: %s" % moth,
                "brain: %s" % call.get("brain", ""),
                "stamp: %s" % (call.get("stamp") or call.get("status")),
                "grade: %s" % call.get("grade", "pending_key"),
                "proof quote: %s" % proof.get("quote", ""),
                "page: %s" % proof.get("page_url", entry.get("url", "")),
                "ran_utc: %s" % data["ran_utc"],
                "sealed_key_sha256: %s" % data["sealed_key_sha256"],
                "",
            ])
            out = connectors.box_upload(name, text, existing.get(name))
            uploaded.append(out)
            print("box", out["name"], out["id"])
    summary = "\n".join(
        ["LootMoth Brood blind run, raw stamps",
         "ran_utc: %s" % data["ran_utc"],
         "stamps_published: %s" % data["stamps_published"],
         "pending_entries: %s" % data["pending_entries"],
         "sealed_key_sha256: %s" % data["sealed_key_sha256"],
         "grades: pending the trap author's key reveal", ""]
        + ["%s %s %s" % (e["id"], m, c.get("stamp") or c.get("status"))
           for e in data["blind_ledger"] for m, c in e["calls"].items()]
        + [""])
    out = connectors.box_upload(
        "lootmoth-blind-run-summary.txt", summary,
        existing.get("lootmoth-blind-run-summary.txt"))
    print("box", out["name"], out["id"])
    print("uploaded", len(uploaded) + 1,
          "at", datetime.now(timezone.utc).isoformat())


if __name__ == "__main__":
    main()
