"""Score four held-out pilot submissions in A, B, C, D order."""

import argparse
import json
from pathlib import Path

from scout.campaign import without_duplicates

from . import suite


AXES = ("machine", "model", "requirement")


def _read(path, expected):
    records = json.loads(path.read_bytes(), object_pairs_hook=without_duplicates)
    if not isinstance(records, list):
        raise ValueError(f"{path}: expected an array of decisions")
    observed = {}
    for i, record in enumerate(records):
        if (not isinstance(record, dict) or set(record) != {*AXES, "status"}
                or not all(isinstance(value, str) for value in record.values())
                or record["status"] not in ("Verified", "Violated", "Inconclusive")):
            raise ValueError(f"{path}: malformed decision at index {i}")
        key = tuple(record[name] for name in AXES)
        if key not in expected or key in observed:
            raise ValueError(f"{path}: unknown or repeated decision {key}")
        observed[key] = record["status"]
    return observed


def score(paths):
    frozen = suite.verify()
    expected = {(machine, model, claim): status
                for machine, task in frozen.items() if task["split"] == "heldout"
                for model, claims in task["expected"].items() for claim, status in claims.items()}
    arms = {arm: _read(path, expected) for arm, path in zip("ABCD", paths, strict=True)}
    results = {}
    for arm, observed in arms.items():
        correct = sum(status == expected[key] for key, status in observed.items())
        inconclusive = sum(status == "Inconclusive" for status in observed.values())
        results[arm] = dict(correct=correct, incorrect=len(observed) - correct - inconclusive,
                            missing=len(expected) - len(observed), inconclusive=inconclusive)
    differences = []
    for key, answer in expected.items():
        votes = {arm: observed.get(key) for arm, observed in arms.items()}
        if any(status != answer for status in votes.values()):
            differences.append(dict(zip(AXES, key), expected=answer, observed=votes))
    return dict(schema="scout-pilot-score/1", split="heldout", freeze_sha256=suite.FROZEN_SHA256,
                decisions_per_arm=len(expected), arms=results, mismatches=differences,
                passed=not differences)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arm in "ABCD":
        parser.add_argument(arm, type=Path, help=f"JSON array of decisions for arm {arm}")
    args = parser.parse_args()
    try:
        report = score([args.A, args.B, args.C, args.D])
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
