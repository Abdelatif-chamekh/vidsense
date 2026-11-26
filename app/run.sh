#!/usr/bin/env bash
# VidSense by AlgerixLabs - start on Linux / macOS
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  . .venv/bin/activate
  pip install --upgrade pip
  pip install -r requirements.txt
else
  . .venv/bin/activate
fi
[ -f .env ] || cp .env.example .env
command -v ffmpeg >/dev/null || echo "WARNING: ffmpeg not found (apt install ffmpeg / brew install ffmpeg)"
exec python -m uvicorn app.main:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
