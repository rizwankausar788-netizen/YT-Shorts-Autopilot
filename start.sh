#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

echo "🚀 YT Shorts Autopilot start ho raha hai..."

# Build frontend if missing
if [ ! -d "$ROOT_DIR/frontend/dist" ]; then
  echo "📦 Frontend build ho raha hai (ek baar lagega)..."
  (cd "$ROOT_DIR/frontend" && npm install && npm run build)
fi

# Set up Python venv if missing
if [ ! -d "$ROOT_DIR/backend/.venv" ]; then
  echo "🐍 Python environment ready ho raha hai..."
  python3 -m venv "$ROOT_DIR/backend/.venv"
  "$ROOT_DIR/backend/.venv/bin/pip" install -r "$ROOT_DIR/backend/requirements.txt"
fi

export PYTHONPATH="$ROOT_DIR/backend:$ROOT_DIR"
export PORT="${PORT:-8000}"

echo "✅ App ready! Browser me kholein: http://localhost:${PORT}"
exec "$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port "$PORT" --app-dir "$ROOT_DIR/backend"
