#!/bin/bash
# One-step setup and launch for macOS. Safe to run every time:
# the first run installs everything, later runs just start the app.
#   bash start_mac.sh
set -e
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"

# uv installs Python 3.11 inside your user folder, so nothing system-wide changes
if ! command -v uv >/dev/null; then
  echo "==> Installing uv (Python manager)"
  installer="$(mktemp)"
  curl -LsSf https://github.com/astral-sh/uv/releases/latest/download/uv-installer.sh -o "$installer"
  sh "$installer"
  rm -f "$installer"
fi

if [ ! -x .venv/bin/python ]; then
  echo "==> Creating the Python 3.11 environment"
  uv venv --python 3.11 .venv
fi

echo "==> Checking libraries (the first time takes a few minutes)"
uv pip install --python .venv/bin/python -r requirements.txt

# Trusted certificates for the camera and voice model downloads
export SSL_CERT_FILE="$(.venv/bin/python -c 'import certifi; print(certifi.where())')"

# Open the dashboard once the server answers
( for _ in $(seq 60); do
    if curl -s -o /dev/null http://localhost:8000; then open http://localhost:8000; break; fi
    sleep 1
  done ) &

echo "==> Starting. Press Ctrl+C to stop."
exec .venv/bin/python app.py
