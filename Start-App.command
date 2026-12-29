#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PORT="${PORT:-8000}"

# Auto-open default browser shortly after server starts
(sleep 3 && (open "http://localhost:${PORT}" 2>/dev/null || xdg-open "http://localhost:${PORT}" 2>/dev/null || true)) &

exec "$ROOT_DIR/start.sh"
