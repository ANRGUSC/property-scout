#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
repos="${SCOUT_REPOS:-$(dirname "$PWD")}"
export SR_HOME="${SR_HOME:-$repos/stateright-frontends}"
export PATH="$SR_HOME/engine/target/release:$PATH"
export PYTHONPATH="$PWD:$SR_HOME/python${PYTHONPATH:+:$PYTHONPATH}"
out="${1:?fresh absolute output directory required}"
mkdir "$out"
(cd evaluation; sha256sum -c frozen.sha)
python3 integration.py "$repos" "$out/study"
python3 evaluation/score.py "$repos" "$out/study" "$out/raw" A B auto
python3 evaluation/summarize.py "$out/raw"
diff -u evaluation/scores/scores.json "$out/raw/scores.json"
if command -v lean >/dev/null; then
  python3 -m scout lean "$repos/sdde" "$out/study/sdde" -o "$out/lean"
  diff -u evaluation/lean/Scout.lean "$out/lean/Scout.lean"
  (cd "$out/lean"
   sed 's/seller_paid.val == 7/seller_paid.val == 6/g' Scout.lean > Negative.lean
   if LEAN_PATH=. lean Negative.lean > negative.log 2>&1; then exit 1; fi
   test "$(grep -c 'is false' negative.log)" = 2)
else
  echo "Lean missing. Skipped proof tests."
fi
