"""Exercise the installed CLI outside the checkout, with no imported Scout code."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def main(exe, manifest, dual):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = Path(shutil.copytree(manifest.parent, root / "inputs")) / manifest.name
        db = root / "project.db"
        approvals = ["--model", "drain", "--model", "stalled"]
        backend = ["--backend", "dual" if dual else "portable"]

        def invoke(*args, expected=0):
            p = subprocess.run([exe, *args], cwd=root, text=True, capture_output=True, timeout=120)
            if p.returncode != expected:
                raise AssertionError((args, p.returncode, p.stderr))
            return json.loads(p.stdout) if p.stdout else None

        assert invoke("discover", path, *approvals)["schema"] == "scout-inventory/1"
        assert invoke("init", db, path, *approvals)["version"] == 1
        assert len(invoke("plan", db, "--budget", "2")["selected"]) == 2
        first = invoke("run", db, "--budget", "2", *backend, "--fail-on-review", expected=1)
        assert first["repeated"] and first["audit"]["violations_replayed"] == 1
        assert first["audit"]["cross_check_violations_replayed"] == int(dual)
        assert first["audit"]["coverage_violations_replayed"] == 6
        assert invoke("coverage", db)["coverage"]["gated_inconclusive"] == 4
        pending = invoke("review-template", db)
        assert len(pending) == 4 and all(not r["reviewer"] for r in pending)
        record = invoke("export", db)
        assert all(sum(g["status"] == "pass" for g in c["gates"].values()) == 4 + int(dual)
                   for c in record["gates"])
        ledger = root / "frozen.json"
        ledger.write_text(json.dumps(record["ledger"]))
        assert invoke("campaign-audit", path, ledger, *approvals) == first["audit"]
        # Keep the contract and model ID fixed and change only the selected implementation.
        spec = json.loads(path.read_bytes())
        drain, stalled = spec["models"]
        drain.update(path=stalled["path"], sha256=stalled["sha256"], revision="negative-control")
        path.write_text(json.dumps(spec))
        assert invoke("expand", db, path, *approvals)["version"] == 2
        assert invoke("coverage", db)["coverage"]["stale"] == 2
        assert invoke("plan", db, "--budget", "1")["selected"] == ["drain"]
        shutil.rmtree(path.parent)
        assert invoke("run", db, *approvals, *backend)["run_id"] == 2
        diff = invoke("regress", db, "--baseline", "1", "--fail-on-review", expected=1)
        assert [(r["model"], r["requirement"]) for r in diff["changes"]
                if r["change"] == "new-violation"] == [("drain", "drains-after-stop")]
        assert len(invoke("history", db)) == 2
        assert invoke("export", db, "--run-id", "1") == record
        invoke("report", db, "--run-id", "1", "-o", "review.html")
        assert "Inconclusive" in (root / "review.html").read_text(encoding="utf-8")
        print("Installed project passed with", backend[-1], "checking and a matched regression")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--dual", action="store_true")
    args = parser.parse_args()
    main(args.exe, args.manifest, args.dual)
