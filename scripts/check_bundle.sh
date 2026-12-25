#!/bin/bash
# Follow the public instructions with a finished download, in a home folder that has never seen Peerless.
#   scripts/check_bundle.sh dist/peerless-6.2.1-macos-arm64.tar.gz
set -eu
FILE="$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")"; NAME="$(basename "$FILE" .tar.gz)"
T="$(mktemp -d "${TMPDIR:-/tmp}/peerless-stranger.XXXXXX")"; T="$(cd "$T" && pwd -P)"; trap 'rm -rf "$T"' EXIT; mkdir "$T/home" "$T/download"
run(){ env -i HOME="$T/home" PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=en_US.UTF-8 TMPDIR="$T" PEERLESS_NO_BROWSER=1 "$@"; }
ok(){ printf 'ok    %s\n' "$1"; }; no(){ printf 'FAIL  %s\n' "$1"; exit 1; }
tar -tzf "$FILE" | grep -vE "^$NAME/" && no "files outside the named folder"; tar -tzf "$FILE" | grep -v '/certifi/cacert.pem$' | grep -iE '\.(sqlite3?|db|log|env|pem|key)$|/\.git/|__pycache__|/tests/|chat|ledger' && no "unexpected files inside"; ok "only expected files inside"
mkdir "$T/look" && tar -xzf "$FILE" -C "$T/look"; FOUND="$(LC_ALL=C grep -rlaE "/var/folders/[a-z0-9]{2}/|$([ -n "${CI:-}" ] && pwd -P || echo "$HOME")/" "$T/look" | head -3 || true)"; [ -z "$FOUND" ] || no "a path of the build computer inside: $FOUND"; rm -rf "$T/look"; ok "no paths of the build computer"
tar -xzf "$FILE" -C "$T/download"; D="$T/download/$NAME"; (cd "$D" && shasum -a 256 -c CONTENTS.sha256 >/dev/null 2>&1) || no "contents do not match their list"; ok "contents match their list"
if command -v xattr >/dev/null; then cp -R "$T/download" "$T/browser"; xattr -w com.apple.quarantine "0081;00000000;Browser;" "$T/browser/$NAME/runtime/bin/python"
  for x in "peerless status" install.sh; do run /bin/sh -c "\"$T/browser/$NAME/\"$x" > "$T/b.txt" 2>&1 && no "a copy macOS would block was started"; grep -q "came through a browser" "$T/b.txt" || no "no clear message for a browser download"; done
  [ -z "$(ls -A "$T/home")" ] || no "the refused copy changed something"; rm -rf "$T/browser"; ok "a browser download is explained before anything runs"; fi
run "$D/peerless" demo > "$T/talk.txt" 2>&1 || { cat "$T/talk.txt"; no "demo conversation"; }; grep -q "Codex, disagrees" "$T/talk.txt" && grep -q SIMULATED "$T/talk.txt" || no "demo conversation result"
run "$D/peerless" demo --staged > "$T/demo.txt" 2>&1 || { cat "$T/demo.txt"; no "demo without installing"; }; grep -q "exit code 0: verified" "$T/demo.txt" && grep -q SIMULATED "$T/demo.txt" || no "demo result"; ok "demo runs before installing, labelled as simulated"
[ -z "$(ls -A "$T/home")" ] || no "the demo wrote into the home folder: $(ls -A "$T/home")"; ok "the demo left nothing in the home folder"
run "$D/install.sh" > "$T/i1.txt" || { cat "$T/i1.txt"; no "install"; }; grep -q "is installed" "$T/i1.txt" || no "install message"; ok "installed without any assistant"
run "$D/install.sh" >/dev/null || no "second install"; ok "installing twice is harmless"; rm -rf "$T/download"
P="$T/home/.peerless/bin/peerless"; [ -x "$T/home/.local/bin/peerless" ] || no "no short command"; cd /; run "$T/home/.local/bin/peerless" setup | grep -q "Local checks work now" || no "setup"; ok "works after the download is deleted, from another folder"
mkdir "$T/my project" && cd "$T/my project" && run git init -q && echo 'x = 1' > a.py && run git add . ; run "$P" status | grep -q "Review is not finished" || no "status in a new repository"; run "$P" check >/dev/null 2>&1 && no "an unreviewed change passed the gate"; ok "an unreviewed change is reported and does not pass the gate"
run "$P" adapter ask local >/dev/null; run "$P" status | grep -q "no independent review" || no "local rules counted as a review"; ok "local rules help and do not count as a review"
run "$P" uninstall --text >/dev/null; run "$P" uninstall --delete-data | grep -q "would delete" || no "deletion preview"; [ -d "$T/home/.peerless" ] || no "deleted without a yes"; run "$P" uninstall --delete-data --yes >/dev/null; [ ! -e "$T/home/.peerless" ] && [ ! -e "$T/home/.local/bin/peerless" ] || no "something was left behind"; [ -f "$T/my project/a.py" ] || no "project touched"; ok "removed completely, the project is untouched"
echo "PASS  $NAME"
