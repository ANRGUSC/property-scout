#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
repos="${SCOUT_REPOS:-$(dirname "$PWD")}"
export SR_HOME="${SR_HOME:-$repos/stateright-frontends}"
export PATH="$SR_HOME/engine/target/release:$SR_HOME/engine-upstream/target/release:$PATH"
out="${SCOUT_OUTPUT:-$PWD/rerun}"
mkdir -p "$out"
if [[ ! -x "$SR_HOME/engine/target/release/stateright-engine" || ! -x "$SR_HOME/engine-upstream/target/release/stateright-upstream" ]]; then
    make -C "$SR_HOME" engines
fi
python3 -m unittest discover -s tests
python3 tests/validation.py "$out"
args=(--out "$out" --repos "$repos")
case "${1:-frozen}" in
  frozen) args+=(--frozen) ;;
  source) ;;
  *) echo "use frozen or source" >&2; exit 2 ;;
esac
python3 evaluate.py "${args[@]}"
python3 stress.py "$out"
python3 native.py "${args[@]}"
python3 extend.py "$out"
python3 controls.py "$out"
python3 verify_results.py "$out"
if [[ "${SCOUT_PORTABLE:-0}" == 1 ]]; then
    make -C "$SR_HOME" labs
    python3 portability.py "$out"
fi
python3 build_report.py "$out" "$out/Property-Scout.html"
