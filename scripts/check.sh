#!/usr/bin/env bash
# Local and CI checks: bash -n, shellcheck, py_compile, unit tests (relay, peer-sock, iptables helpers, and the
# hardening claims and file:line references of docs/threat-model.md), plugin manifests.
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
  host/bin/notif
  host/backup/devbox-backup
  host/backup/devbox-gdrive-auth
  host/lib/*.sh
)
# Python: the relay daemon and peer-sock have no .py extension.
PY_FILES=(host/bin/devbox-relay host/bin/peer-sock tests/test_relay.py tests/test_peer_sock.py tests/test_hardening_claims.py
  tests/test_iptables_rules.py)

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

step "plugin manifests (skipped when absent)"
plugin=.claude-plugin/plugin.json
market=.claude-plugin/marketplace.json
for f in "$plugin" "$market"; do
  if [ -f "$f" ]; then
    python3 -m json.tool "$f" >/dev/null
    echo "ok  $f"
  fi
done
if [ -f "$plugin" ] && [ -f "$market" ]; then
  python3 -B -I - "$plugin" "$market" <<'PY'
import json, sys
plugin = json.load(open(sys.argv[1]))
market = json.load(open(sys.argv[2]))
names = [p.get("name") for p in market.get("plugins", [])]
if not names or names[0] != plugin.get("name"):
    sys.exit(f"marketplace plugins[0].name {names[:1]} does not match plugin.json name {plugin.get('name')!r}")
print("ok  marketplace plugin name matches plugin.json")
PY
fi

step "relay self-test"
python3 -B host/bin/devbox-relay test >/dev/null
echo "ok"

printf '\nall checks passed\n'
