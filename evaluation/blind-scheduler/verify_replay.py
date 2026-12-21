"""Compare a new scheduler run to the frozen pilot with pinned 0.4 binaries."""

from pathlib import Path
import json
import sys


def verify(actual):
    expected = json.loads(Path(__file__).with_name("results.json").read_text())
    expected["engine_sha256"] = {
        "stateright-engine": "8f81b90d6cd8330e28fc4e817e33793d8d867e99a5d37165258df75fc191585c",
        "stateright-upstream": "1cb0274616e6758d6fb60b942c27264e29b04bcefe6ea49a8110554b4ad2b888",
    }
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("scheduler results or Frontends v0.4.0 binary identities changed")


if __name__ == "__main__":
    verify(json.load(sys.stdin))
