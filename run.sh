#!/usr/bin/env bash
# Starts the tab generator at http://127.0.0.1:8000 and opens it in your browser. Ctrl+C to stop.
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Run ./setup.sh first."; exit 1; }
export PATH="/opt/homebrew/bin:$PATH"  # Homebrew's ffmpeg / yt-dlp on Macs
( sleep 3; command -v open >/dev/null && open http://127.0.0.1:8000 || xdg-open http://127.0.0.1:8000 ) >/dev/null 2>&1 &
exec .venv/bin/python web/server.py
