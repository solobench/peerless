#!/bin/sh
# Get Peerless for a Mac.
#
#   curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh -s demo
#   curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh
#
#   demo         plays the offline demo from a temporary folder and leaves nothing behind
#   (nothing)    installs the program for you and connects the assistants found on this Mac
#   no-hosts     installs the program and leaves your assistants' settings alone
#
# It downloads one release from GitHub and compares it with the published SHA-256 sum before anything in it runs.
# No administrator rights. Everything is inside main, so a download that is cut off runs nothing.
set -eu

VERSION=6.0.1
FROM="${PEERLESS_FROM:-https://github.com/hcheckpoint007-coder/peerless/releases/download/v$VERSION}"          # another address is for tests

stop() { printf '%s\n' "$*" >&2; exit 1; }

main() {
  want="${1:-install}"
  case "$want" in demo|install|no-hosts) ;; *) stop "Use demo, no-hosts, or nothing." ;; esac
  [ "$(uname -s)" = Darwin ] || stop "This download is for Mac. For other systems see https://github.com/hcheckpoint007-coder/peerless/blob/main/docs/install.md"
  major="$(sw_vers -productVersion | cut -d. -f1)"; [ "$major" -ge 15 ] || stop "Peerless needs macOS 15 or later. This Mac has $(sw_vers -productVersion)."
  arch="$(uname -m)"
  # A Terminal under Rosetta says x86_64 on Apple silicon
  if [ "$arch" = x86_64 ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = 1 ]; then arch=arm64; fi
  case "$arch" in arm64|x86_64) ;; *) stop "There is no download for this processor ($arch)." ;; esac
  name="peerless-$VERSION-macos-$arch"

  tmp="$(mktemp -d "${TMPDIR:-/tmp}/peerless-get.XXXXXX")"
  trap 'rm -rf "$tmp"' EXIT
  trap 'exit 130' INT TERM

  printf 'Downloading Peerless %s (15 MB)\n' "$VERSION"
  curl -fL --proto '=https,file' --progress-bar -o "$tmp/$name.tar.gz" "$FROM/$name.tar.gz" || stop "The download did not finish. Nothing was installed."
  curl -fsSL --proto '=https,file' -o "$tmp/SHA256SUMS" "$FROM/SHA256SUMS" || stop "The list of sums could not be read. Nothing was installed."
  sum="$(awk -v f="$name.tar.gz" '$2 == f { print $1 }' "$tmp/SHA256SUMS")"
  [ -n "$sum" ] || stop "There is no published sum for $name. Nothing was installed."
  [ "$(shasum -a 256 "$tmp/$name.tar.gz" | cut -d' ' -f1)" = "$sum" ] || stop "The file does not match its published sum. Nothing was unpacked or run."
  printf 'The file matches its published sum\n\n'
  tar -xzf "$tmp/$name.tar.gz" -C "$tmp"

  case "$want" in
    demo) "$tmp/$name/peerless" demo </dev/null
          printf '\nThat was the demo. Nothing was installed. To install Peerless, run the same line without "-s demo".\n' ;;
    no-hosts) "$tmp/$name/install.sh" --no-hosts </dev/null ;;
    install) "$tmp/$name/install.sh" </dev/null ;;
  esac
}

main "$@"
