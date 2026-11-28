#!/bin/bash
set -e

cd "$(dirname "$0")"

echo "Starting StrideDesk..."

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: Python 3 is not installed."
  echo "Please install Python 3 from https://www.python.org/downloads/macos/ and try again."
  read -r -p "Press Enter to close..."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "Setting up local Python environment (.venv) for first launch..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

if ! python -c "import fastapi, uvicorn, sqlalchemy, httpx, bs4" >/dev/null 2>&1; then
  echo "Installing required Python dependencies..."
  python -m pip install --upgrade pip >/dev/null 2>&1 || true
  python -m pip install -r requirements.txt
fi

echo "StrideDesk is running at http://127.0.0.1:8000"
echo "Keep this Terminal window open while using StrideDesk (press Ctrl+C to stop)."

(sleep 2 && open "http://127.0.0.1:8000") &

python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
