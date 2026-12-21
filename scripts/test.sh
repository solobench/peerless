#!/bin/sh
# Offline test suite. Never calls a model. Uses throwaway install and state folders.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d "${TMPDIR:-/tmp}/peerless-test.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir -m 700 "$tmp/home" "$tmp/state"
export PEERLESS_HOME="$tmp/home" PEERLESS_STATE="$tmp/state"
# Fake provider CLIs: the suite never runs Codex, Claude Code or Antigravity.
export PEERLESS_BIN_DIR="$(pwd)/tests/fake_cli"
PY="${PYTHON:-python3}"
if [ "$#" -gt 0 ]; then
  # Run named tests, e.g. scripts/test.sh test_kit.Kit.test_worker_controls
  cd tests && PYTHONPATH=../src:. exec "$PY" -B -m unittest "$@"
fi
PYTHONPATH=src exec "$PY" -B -m unittest discover -s tests -t tests
