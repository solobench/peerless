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
# It downloads one release from GitHub and compares it with the published SHA-256 sum and with the sum in this script before anything in it runs.
# No administrator rights. A script that arrives cut off runs nothing.
set -eu

VERSION=6.0.2
# The sums of the two files, written here after they were built. A changed release page alone is then not enough.
SUM_arm64=fe60b9c751e2c02330361b7ae6e10006c0248f9dfc7e0afc5047649418bf8ca1
SUM_x86_64=12ce9c3251c1603f109aeb0bbe866547cdb8c0bdb902fc2ac231560dfce72e70
FROM="${PEERLESS_FROM:-https://github.com/hcheckpoint007-coder/peerless/releases/download/v$VERSION}"          # another address is for tests

stop() { printf '%s\n' "$*" >&2; exit 1; }

main() {
  [ $# -le 1 ] || stop "Use demo, no-hosts, or nothing, and only one of them. Nothing was installed."
  want="${1:-install}"
  [ "$(id -u)" != 0 ] || stop "Run this without sudo. Peerless installs only for you and needs no administrator."
  case "$want" in demo|install|no-hosts) ;; *) stop "Use demo, no-hosts, or nothing." ;; esac
  [ "$(uname -s)" = Darwin ] || stop "This download is for Mac. For other systems see https://github.com/hcheckpoint007-coder/peerless/blob/main/docs/install.md"
  major="$(sw_vers -productVersion | cut -d. -f1)"; [ "$major" -ge 15 ] || stop "Peerless needs macOS 15 or later. This Mac has $(sw_vers -productVersion)."
  arch="$(uname -m)"
  # A Terminal under Rosetta says x86_64 on Apple silicon
  if [ "$arch" = x86_64 ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = 1 ]; then arch=arm64; fi
  case "$arch" in arm64|x86_64) ;; *) stop "There is no download for this processor ($arch)." ;; esac
  name="peerless-$VERSION-macos-$arch"

  # The demo and every review read Git. Without Apple's command line tools /usr/bin/git only opens a dialog.
  xcode-select -p >/dev/null 2>&1 || stop "Peerless needs Apple's Git (/usr/bin/git), even if you have another one. Install it with: xcode-select --install"
  /usr/bin/git --version >/dev/null 2>&1 || stop "Apple's Git does not start. To see why, run: /usr/bin/git --version"

  tmp="$(mktemp -d "${TMPDIR:-/tmp}/peerless-get.XXXXXX")"
  trap 'rm -rf "$tmp"' EXIT
  trap 'exit 130' INT TERM HUP

  [ -z "${PEERLESS_FROM:-}" ] || printf 'Taking the files from %s\n' "$FROM"
  printf 'Downloading Peerless %s (22 MB)\n' "$VERSION"
  curl -fL --connect-timeout 20 --speed-limit 1000 --speed-time 60 --proto '=https,file' --progress-bar -o "$tmp/$name.tar.gz" "$FROM/$name.tar.gz" || stop "The download did not finish. Nothing was installed."
  curl -fsSL --connect-timeout 20 --max-time 60 --proto '=https,file' -o "$tmp/SHA256SUMS" "$FROM/SHA256SUMS" || stop "The list of sums could not be read. Nothing was installed."
  sum="$(awk -v f="$name.tar.gz" '$2 == f { print $1 }' "$tmp/SHA256SUMS")"
  [ -n "$sum" ] || stop "There is no published sum for $name. Nothing was installed."
  [ "$(shasum -a 256 < "$tmp/$name.tar.gz" | cut -d' ' -f1)" = "$sum" ] || stop "The file does not match its published sum. Nothing was unpacked or run."
  if [ -z "${PEERLESS_FROM:-}" ]; then
    case "$arch" in arm64) own=$SUM_arm64 ;; *) own=$SUM_x86_64 ;; esac
    [ "$own" = "$sum" ] || stop "The published file is not the one this script was made for. Nothing was unpacked or run."
  fi
  printf 'The file matches its published sum\n\n'
  printf 'Unpacking\n'
  tar -xzf "$tmp/$name.tar.gz" -C "$tmp"

  case "$want" in
    demo) TMPDIR="$tmp" "$tmp/$name/peerless" demo </dev/null
          printf '\nThat was the demo. Nothing was installed. To install Peerless, run the same line and end it with just: sh\n' ;;
    no-hosts) "$tmp/$name/install.sh" --no-hosts </dev/null ;;
    install) "$tmp/$name/install.sh" </dev/null ;;
  esac
}

# In braces: if the last characters are missing, the shell refuses the whole line and runs nothing.
{ main "$@"; exit; }
