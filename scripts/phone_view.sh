#!/usr/bin/env bash
# Starts TeachBack if needed and opens it in a phone-sized Chromium window on this PC.
set -e
cd "$(dirname "$0")/.."
PORT="${PORT:-7860}"
if ! curl -s -o /dev/null "http://127.0.0.1:$PORT/"; then
  PORT="$PORT" nohup .venv/bin/python app.py > .phone_view.log 2>&1 &
  for _ in $(seq 1 60); do
    curl -s -o /dev/null "http://127.0.0.1:$PORT/" && break
    sleep 1
  done
fi
chromium --user-data-dir="$PWD/.browser-profile" --app="http://127.0.0.1:$PORT" --window-size=390,844 >/dev/null 2>&1 &
echo "TeachBack phone view: http://127.0.0.1:$PORT (log: .phone_view.log)"
