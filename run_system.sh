#!/usr/bin/env bash
# Entry point for the health report system (Linux, macOS, WSL2).
# Example:
#   ./run_system.sh --seed-data --generate-pdf --output report.pdf
#
# The first run may install matplotlib into a private .venv folder.
# Nothing here ever waits for keyboard input.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$ROOT/.venv"

can_plot() {
  "$1" -c "import matplotlib" >/dev/null 2>&1
}

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 was not found. Install Python 3.6+." >&2
  exit 1
fi

if can_plot python3; then
  PYTHON="python3"
elif can_plot "$VENV/bin/python"; then
  PYTHON="$VENV/bin/python"
else
  echo "First run: installing matplotlib into .venv ..." >&2
  rm -rf "$VENV"
  if ! python3 -m venv "$VENV" >&2 || \
     ! "$VENV/bin/python" -m pip install --quiet \
       --disable-pip-version-check \
       -r "$ROOT/requirements.txt" >&2; then
    echo "Error: could not install matplotlib automatically." >&2
    echo "Try: python3 -m pip install --user matplotlib" >&2
    exit 1
  fi
  PYTHON="$VENV/bin/python"
fi

export PYTHONDONTWRITEBYTECODE=1
exec "$PYTHON" "$ROOT/src/main.py" "$@"
