"""Public-entry-point regression (native Frontends required)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main(exe, manifest):
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / "ledger.json"
        def run(*extra):
            return subprocess.run(
                [exe, "campaign", manifest, "-o", str(path), "--fail-on-review", *extra],
                text=True, capture_output=True, check=False, timeout=120, cwd=root,
            )
        clean = run("--model", "drain")
        assert clean.returncode == 0, clean
        flagged = run("--model", "drain", "--model", "stalled")
        assert flagged.returncode == 1, flagged
        report = json.loads(path.read_bytes())
        actual = {(c["model"], c["requirement"]): c for c in report["cells"]}
        assert {k: c["status"] for k, c in actual.items()} == {
            ("drain", "drains-after-stop"): "Verified",
            ("drain", "never-reopens"): "Verified",
            ("stalled", "drains-after-stop"): "Violated",
            ("stalled", "never-reopens"): "Verified",
        }
        assert "trace" in actual[("stalled", "drains-after-stop")]["result"]
        assert report["review_queue"] == [
            {"requirement": "drains-after-stop", "model": "stalled",
             "reason": "replay-counterexample"}
        ]
        bad = run("--model", "unapproved")
        assert bad.returncode == 2, bad
        print("installed native campaign: nominal, replayed violation and invalid approval checked")


if __name__ == "__main__":
    main(*sys.argv[1:])
