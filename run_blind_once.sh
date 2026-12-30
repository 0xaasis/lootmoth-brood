#!/bin/sh
# Blind run, once, inside the window the trap author set:
# 2026-12-28T18:00Z to 2026-12-31T18:00Z. The runner itself
# refuses outside that window and refuses a second run.
#
# The stamps must run inside a Sprite: the model key lives in
# the connector gateway, never on the Sprite and never here.
# This script pushes the frozen code and the sealed pages to
# the Careful Sprite as-is, runs the harness there, and pulls
# blind-stamps.json back. It never prints a page.
#
# Schedule: run at 2026-12-28T18:05Z, once. After it finishes,
# publish blind-stamps.json, then ask the trap author to reveal the key
# and grade with: python3 blind_grade.py revealed-key.json
set -eu
cd "$(dirname "$0")"
FLY="${FLY:-$HOME/.fly/bin/fly}"
SPRITE="${SPRITE:-lootmoth-mother-careful}"

if [ -f blind-stamps.json ]; then
  echo "blind-stamps.json exists. Once means once." >&2
  exit 1
fi

"$FLY" sprites file push -s "$SPRITE" -r -p blind-pages /home/sprite/app/blind-pages
for f in blind_pages.py blind_grade.py moths.py connectors.py; do
  "$FLY" sprites file push -s "$SPRITE" -p "$f" "/home/sprite/app/$f"
done

"$FLY" sprites exec -s "$SPRITE" -- sh -c '
  set -eu
  cd /home/sprite/app
  set -a
  [ -f "$HOME/.lootmoth-model.env" ] && . "$HOME/.lootmoth-model.env"
  set +a
  python3 blind_pages.py
'

"$FLY" sprites file pull -s "$SPRITE" -p /home/sprite/app/blind-stamps.json blind-stamps.json
echo "stamps pulled: blind-stamps.json"
echo "next: publish the stamps, ask the trap author for the key reveal,"
echo "then python3 blind_grade.py revealed-key.json"
