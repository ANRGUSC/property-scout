"""Compare Node Map, Python OrderedDict and a separate list oracle at depth five."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess

from scout.adapters import fingerprint
from . import fidelity, oracle

PROBE = Path(__file__).with_name("map_probe.mjs")
PREFIXES = sum(4**n for n in range(6))


def probe():
    result = subprocess.run(["node", str(PROBE)], capture_output=True, check=True, timeout=15)
    data = json.loads(result.stdout)
    if (not isinstance(data, dict) or set(data) != {"node", "lru", "fifo"}
            or not isinstance(data["node"], str) or not data["node"]):
        raise ValueError("invalid Node probe output")
    return data


def compare(receipt, rows, refresh):
    """Compare complete, ordered observations, retaining JSON type distinctions."""
    policy = "lru" if refresh else "fifo"
    if not isinstance(rows, list) or len(rows) != PREFIXES:
        raise ValueError(f"{policy} needs {PREFIXES} Node prefixes")
    if receipt["depth"] != 5 or oracle.verify(receipt, refresh) != PREFIXES:
        raise ValueError(f"{policy} needs the full depth-five Python receipt")
    for expected, actual in zip(receipt["histories"], rows, strict=True):
        if fingerprint(expected) != fingerprint(actual):
            raise ValueError(f"{policy} Node mismatch at {expected['path']!r}")
    return dict(prefixes=len(rows), observations_sha256=fingerprint(rows),
                python_receipt_sha256=fingerprint(receipt))


def run():
    data = probe()
    policies = {name: compare(fidelity.cache(refresh, depth=5), data[name], refresh)
                for name, refresh in (("lru", True), ("fifo", False))}
    root = PROBE.parent
    sources = {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
               for name in (PROBE.name, "build.py", "fidelity.py", "oracle.py", "cross_runtime.py")}
    result = dict(schema="scout-cache-cross-runtime/1", status="pass", depth=5,
                  node=data["node"], python=platform.python_version(),
                  policies=policies, sources_sha256=sources,
                  scope="Serial reads of A/B/C and clear on the two capacity-two wrappers.")
    return dict(result, sha256=fingerprint(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        print(json.dumps(run(), indent=2, sort_keys=True))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"cache comparison failed: {exc}\n")


if __name__ == "__main__":
    main()
