#!/usr/bin/env bash
# Start both servers locally. Backend: http://localhost:8000  UI: http://localhost:3000
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

# Prefer the backend virtualenv's uvicorn so this works even without activating the venv.
if [ -x "$ROOT/backend/venv/bin/uvicorn" ]; then
  UVICORN="$ROOT/backend/venv/bin/uvicorn"
else
  UVICORN="uvicorn"
fi

(cd backend && "$UVICORN" app.main:app --reload --port 8000) &
BACK=$!
trap "kill $BACK" EXIT
cd frontend && npm run dev
