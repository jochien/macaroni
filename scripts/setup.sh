#!/usr/bin/env bash
# scripts/setup.sh — bootstrap a macaroni dev environment.
#
# macaroni requires Python >= 3.10 (see pyproject.toml). On some systems the
# default `python3` is older (e.g. macOS ships 3.9), which makes a plain
# `python3 -m venv` fail with a confusing pip error. This script finds a
# suitable interpreter, fails loudly with install hints if none exists, then
# creates .venv and installs the package (editable, with dev extras).
#
# Usage:
#   scripts/setup.sh            # create/refresh .venv and install -e ".[dev]"
#   scripts/setup.sh --recreate # delete an existing .venv first
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

MIN_MAJOR=3
MIN_MINOR=10

recreate=0
for arg in "$@"; do
  case "$arg" in
    --recreate) recreate=1 ;;
    *) echo "unknown arg: $arg" >&2; exit 2 ;;
  esac
done

is_ok() {  # is_ok <python-exe> -> 0 if >= MIN_MAJOR.MIN_MINOR
  "$1" -c "import sys; raise SystemExit(0 if sys.version_info[:2] >= ($MIN_MAJOR, $MIN_MINOR) else 1)" 2>/dev/null
}

PY=""
for cand in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$cand" >/dev/null 2>&1 && is_ok "$cand"; then
    PY="$(command -v "$cand")"
    break
  fi
done

if [ -z "$PY" ]; then
  cat >&2 <<EOF
error: no Python >= ${MIN_MAJOR}.${MIN_MINOR} found on PATH.
macaroni requires Python >= ${MIN_MAJOR}.${MIN_MINOR} (your default python3 may be older).
Install one, then re-run this script:
  • uv:        uv python install 3.12
  • Homebrew:  brew install python@3.12
  • pyenv:     pyenv install 3.12 && pyenv local 3.12
EOF
  exit 1
fi

echo "Using $($PY --version) at $PY"

if [ -d .venv ] && [ "$recreate" -eq 1 ]; then
  echo "Removing existing .venv (--recreate)"
  rm -rf .venv
fi

# If a stale .venv was built with an too-old interpreter, rebuild it.
if [ -d .venv ] && ! is_ok ".venv/bin/python"; then
  echo "Existing .venv uses an unsupported Python; recreating."
  rm -rf .venv
fi

if [ ! -d .venv ]; then
  "$PY" -m venv .venv
fi

# Old pip can't do editable installs of a pyproject-only (PEP 660) project.
.venv/bin/python -m pip install --upgrade pip --quiet
.venv/bin/pip install -e ".[dev]"

echo
echo "Done. Entry points:"
echo "  .venv/bin/roni       # CLI"
echo "  .venv/bin/roni-mcp   # MCP server"
echo "Next: .venv/bin/pytest -q"
