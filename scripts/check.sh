#!/usr/bin/env bash
# Local checks (no CI): tests of every skill and syntax of the Node helpers.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL="$ROOT/skills/reel-montage"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for cand in "$SKILL/.venv/bin/python" "$ROOT/.venv/bin/python"; do
    if [ -x "$cand" ]; then PY="$cand"; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "check: no venv found (skills/reel-montage/.venv or .venv); set PYTHON=..." >&2
  exit 2
fi

echo "check: node syntax"
for f in "$SKILL"/scripts/*.mjs; do
  [ -f "$f" ] || continue
  node --check "$f"
done

echo "check: pytest"
for dir in "$ROOT"/skills/*; do
  [ -d "$dir/tests" ] || continue
  echo "check: ${dir#"$ROOT"/}"
  (cd "$dir" && "$PY" -m pytest -q -p no:cacheprovider tests)
done
