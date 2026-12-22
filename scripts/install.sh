#!/bin/sh
# Install or upgrade Peerless for the current macOS user.
#   scripts/install.sh            install this checkout's version and register it with
#                                 Codex, Claude Code and Antigravity
# Needs: uv (https://docs.astral.sh/uv/) or Python 3.11+. Nothing is sent to any model.
set -eu
umask 077
[ $# = 0 ] || { echo "This script takes no options. To leave the assistants alone: PEERLESS_NO_HOSTS=1 scripts/install.sh. Nothing was changed." >&2; exit 1; }
[ "$(id -u)" != 0 ] || { echo "Run this without sudo. Peerless installs only for you and needs no administrator. Nothing was changed." >&2; exit 1; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"
BASE="${PEERLESS_HOME:-$HOME/.peerless}"
VERSION="$(sed -n "s/^__version__ = '\(.*\)'/\1/p" "$REPO/src/peerless/__init__.py")"
[ -n "$VERSION" ] || { echo "could not read version" >&2; exit 1; }
REL="$BASE/releases/$VERSION"
mkdir -p "$BASE/releases"

# 1. Private runtime with hash-pinned dependencies (binary wheels only, no build scripts).
if [ ! -x "$BASE/runtime/bin/python" ]; then
  if command -v uv >/dev/null 2>&1; then uv venv --quiet --python 3.13 "$BASE/runtime"
  else python3 -m venv "$BASE/runtime"; fi
fi
if command -v uv >/dev/null 2>&1; then
  uv pip install --quiet --python "$BASE/runtime/bin/python" --require-hashes --only-binary :all: -r "$REPO/requirements.lock"
else
  "$BASE/runtime/bin/python" -m pip install --quiet --require-hashes --only-binary :all: -r "$REPO/requirements.lock"
fi

# 2. Immutable release folder. Releases never change after install; bump the version instead.
if [ -d "$REL" ]; then
  if ! diff -rq -x __pycache__ "$REPO/src/peerless" "$REL/peerless" >/dev/null 2>&1; then
    echo "Release $VERSION is already installed with different files. Bump __version__ to install changes." >&2
    exit 1
  fi
else
  mkdir -p "$REL"
  cp -R "$REPO/src/peerless" "$REL/peerless"
  cp "$REPO/requirements.lock" "$REL/requirements.lock"
  find "$REL" -name __pycache__ -type d -prune -exec rm -rf {} +
fi

# 3. Switch 'current', write the launcher and register the MCP server with each assistant.
exec "$BASE/runtime/bin/python" -I -c 'import sys;sys.path.insert(0,sys.argv.pop(1));from peerless.cli import run_cli;run_cli()' "$REL" install
