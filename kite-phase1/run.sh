#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required. Install it from https://www.python.org/downloads/"
  exit 1
fi
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q --disable-pip-version-check -r requirements.txt
PORT="${PORT:-8000}"
echo "Kite Phase 1 is starting at http://127.0.0.1:${PORT}/phase1"
exec python -m uvicorn app:app --host 127.0.0.1 --port "${PORT}"
