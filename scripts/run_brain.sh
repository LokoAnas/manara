#!/usr/bin/env bash
# Start the Leuchtfeuer Brain. Usage: scripts/run_brain.sh [--reload]
set -euo pipefail
cd "$(dirname "$0")/.."

PY=brain/.venv/bin/python
if [ ! -x "$PY" ]; then
  echo "No venv yet. Run:  cd brain && uv venv --python 3.12 && uv pip install -r requirements.txt"
  exit 1
fi

PORT="$(grep -E '^BRAIN_PORT=' .env 2>/dev/null | cut -d= -f2 | tr -d ' ' || echo 8080)"
HOST="$(grep -E '^BRAIN_HOST=' .env 2>/dev/null | cut -d= -f2 | tr -d ' ' || echo 0.0.0.0)"

cd brain
exec ../"$PY" -m uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8080}" "$@"
