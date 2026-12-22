#!/bin/sh
# Install this Peerless for the current macOS user. No administrator rights, no network, no model call.
#   ./install.sh              install and connect the assistants that are on this Mac
#   ./install.sh --no-hosts   install the command only and change no assistant settings
set -eu
umask 077
case "$#:${1:-}" in 0:|1:--no-hosts) ;; *) echo "Unknown option. Use --no-hosts, or nothing. Nothing was changed." >&2; exit 1 ;; esac
[ "$(id -u)" != 0 ] || { echo "Run this without sudo. Peerless installs only for you and needs no administrator. Nothing was changed." >&2; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd -P)"
BASE="${PEERLESS_HOME:-$HOME/.peerless}"
VERSION="$(cat "$HERE/VERSION")"
REL="$BASE/releases/$VERSION"
[ "$(uname -s)" = "$(cat "$HERE/SYSTEM" | cut -d' ' -f1)" ] || { echo "This download is for $(cat "$HERE/SYSTEM"). This computer is $(uname -s) $(uname -m)." >&2; exit 1; }
# macOS marks files that came through a browser and blocks programs without an Apple signature. Say so before anything is run.
Q="$(xattr -p com.apple.quarantine "$HERE/runtime/bin/python" 2>/dev/null | cut -d';' -f1)"
if [ -n "$Q" ] && [ $((0x$Q & 0x40)) -eq 0 ]; then
  echo "macOS would block this copy: it came through a browser, and Peerless is not signed by Apple." >&2
  echo "Use the download command from the README instead. It also checks the file. Nothing was run or changed." >&2; exit 1
fi
"$HERE/runtime/bin/python" -I -c '' 2>/dev/null || { echo "The included runtime does not start on this computer ($(uname -m)). Choose the download for your processor." >&2; exit 1; }
mkdir -p "$BASE/releases"
if [ -d "$REL" ]; then
  for x in app/peerless:peerless app/requirements.lock:requirements.lock runtime:runtime; do
    diff -rq --no-dereference -x __pycache__ "$HERE/${x%%:*}" "$REL/${x#*:}" >/dev/null 2>&1 || { echo "Release $VERSION is already installed with different or missing files (${x#*:}). Nothing was changed. To install this copy, first move that folder away: $REL" >&2; exit 1; }
  done
else
  NEW="$BASE/releases/.new-$VERSION-$$"; trap 'rm -rf "$NEW"' EXIT
  mkdir -p "$NEW"; cp -R "$HERE/app/peerless" "$NEW/peerless"; cp "$HERE/app/requirements.lock" "$NEW/"; cp -R "$HERE/runtime" "$NEW/runtime"
  mv "$NEW" "$REL"; trap - EXIT
fi
PEERLESS_NO_HOSTS="${PEERLESS_NO_HOSTS:-}"; [ $# = 0 ] || PEERLESS_NO_HOSTS=1
export PEERLESS_HOME="$BASE" PEERLESS_NO_HOSTS
"$REL/runtime/bin/python" -I -c 'import sys;sys.path.insert(0,sys.argv.pop(1));from peerless.cli import run_cli;run_cli()' "$REL" install --text
