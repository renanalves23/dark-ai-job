#!/usr/bin/env bash
set -euo pipefail

# Ensure Homebrew is in PATH for ffmpeg and other tools
export PATH="/opt/homebrew/bin:$PATH"

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"

if [ ! -x "$PYTHON_BIN" ]; then
    echo "❌ .venv not found at $PYTHON_BIN. Create it with python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt"
    exit 1
fi

exec "$PYTHON_BIN" "$PROJECT_ROOT/run_dashboard.py" --mode dev "$@"
