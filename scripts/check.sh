#!/usr/bin/env bash
# Local and CI checks: bash -n, shellcheck, py_compile, unit tests (relay, and the hardening claims and
# file:line references of docs/threat-model.md).
# Usage: bash scripts/check.sh
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Shell scripts: everything the repo installs or runs on a host or a Unix client.
SHELL_FILES=(
  host/*.sh
  client/unix/*.sh
  scripts/check.sh
  host/bin/claude-task
  host/bin/devbox-browser
  host/bin/devbox-chrome
  host/bin/devbox-novnc
  host/bin/yt-cookies
)
# Python: the relay daemon has no .py extension.
PY_FILES=(host/bin/devbox-relay tests/test_relay.py tests/test_hardening_claims.py)

# Severity gate: warning and error. Style/info notes are advisory and not enforced.
SHELLCHECK_SEVERITY=warning

step() { printf '\n== %s\n' "$1"; }

step "bash -n"
for f in "${SHELL_FILES[@]}"; do
  bash -n "$f"
  echo "ok  $f"
done

step "shellcheck (severity: $SHELLCHECK_SEVERITY)"
if ! command -v shellcheck >/dev/null 2>&1; then
  echo "shellcheck not found: install it (apt install shellcheck / brew install shellcheck)" >&2
  exit 1
fi
shellcheck -S "$SHELLCHECK_SEVERITY" "${SHELL_FILES[@]}"
echo "ok"

step "py_compile"
# Compile to a throwaway directory so no __pycache__ lands in the tree. The relay has no .py
# extension, so py_compile is called on it explicitly.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
for f in "${PY_FILES[@]}"; do
  python3 -B - "$f" "$tmp" <<'PY'
import os, py_compile, sys
src, out = sys.argv[1:3]
py_compile.compile(src, cfile=os.path.join(out, os.path.basename(src) + ".pyc"), doraise=True)
PY
  echo "ok  $f"
done

step "unittest"
python3 -B -m unittest discover -s tests

step "relay self-test"
python3 -B host/bin/devbox-relay test >/dev/null
echo "ok"

printf '\nall checks passed\n'
