#!/bin/bash
# Try the learner without touching an installed Peerless: own state, no network, a synthetic example folder.
# Usage: try.sh status | observe | cycle | inspect | compare | retract --id ID | rollback | reset
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd -P)
PY=${PYTHON:-$HOME/.peerless/runtime/bin/python}
T=$(cd "${TMPDIR:-/tmp}" && pwd -P)/peerless-learning-try
action=${1:-status}; shift || true
if [ "$action" = reset ]; then rm -rf "$T"; echo "removed $T"; exit 0; fi
export PEERLESS_HOME=$T/home PEERLESS_STATE=$T/state PYTHONPATH=$ROOT/src:$ROOT/tools/learning PYTHONDONTWRITEBYTECODE=1
Q=$("$PY" -c 'import cases; print(cases.CASES[0]["task"])')
if [ ! -d "$T/example" ]; then
  mkdir -p "$T"; mkdir -m 700 "$T/home" "$T/state"; mkdir "$T/example"
  "$PY" - "$T/example" <<'PYTHON'
import sys, cases
from pathlib import Path
for name, text in cases.CASES[0]['files'].items():
    f = Path(sys.argv[1]) / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text)
PYTHON
fi
case "$action" in observe|compare) [ $# -gt 0 ] || set -- --task "$Q";; esac
exec /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$PY" -m peerless learn "$T/example" "$action" "$@"
