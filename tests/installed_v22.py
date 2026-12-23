"""Exercise the portable upgrade and retained native observations from an installed wheel."""
from pathlib import Path
import json
import subprocess
import tempfile
import sys


def run(exe, manifest):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        db = root / "project.db"
        approvals = ["--model", "drain", "--model", "stalled"]

        def invoke(*args, code=0):
            proc = subprocess.run([exe, *args], cwd=root,
                                  capture_output=True, text=True, timeout=180)
            if proc.returncode != code:
                raise AssertionError((args, proc.returncode, proc.stderr[-2000:]))
            return json.loads(proc.stdout) if proc.stdout else None

        invoke("init", db, manifest, *approvals)
        old = invoke("run", db, *approvals)
        previous = invoke("export", db)
        checks = root / "checks.json"
        items = [{"id": f"{model}-recovery", "model": model, "kind": "recover",
                  "formula": "empty"} for model in ("drain", "stalled")]
        items.append({"id": "drain-branch", "model": "drain", "kind": "ctlstar",
                      "formula": ["forall", ["always", ["exists", ["eventually", "empty"]]]]})
        checks.write_text(json.dumps({"schema": "scout-project-checks/1", "checks": items}),
                          encoding="utf-8")
        trial = invoke("run", db, *approvals, "--checks", checks)
        result = invoke("export", db)
        expected = {"drain-recovery": "observed-pass", "stalled-recovery": "violation-observed",
                    "drain-branch": "observed-pass"}
        assert {r["id"]: r["status"] for r in trial["checks"]["results"]} == expected
        assert {r["id"]: r["status"] for r in result["checks"]["results"]} == expected
        assert all("first" in r and "repeat" in r for r in result["checks"]["results"])
        assert result["checks"]["request"]["checks"] == items
        assert all(r["review_required"] is True for r in result["checks"]["results"])
        assert {r["check"] for r in trial["review_queue"] if "check" in r} == expected.keys()
        report = root / "review.html"
        invoke("report", db, "-o", report)
        assert "drain-recovery" in report.read_text(encoding="utf-8")
        # The normal requirements have the same outcome and review requirements.
        assert old["decisions"] == trial["decisions"]
        assert invoke("export", db, "--run-id", str(old["run_id"])) == previous
        assert result["run_id"] != previous["run_id"]

        # The root of trust for a snapshot is its published checksum. Backup and
        # restore should preserve the entire retained observation, even after the
        # operator removes the original supplemental request.
        checks.unlink()
        snapshot = root / "copy.snapshot"
        restored = root / "restored.db"
        sha = invoke("backup", db, snapshot)["sha256"]
        invoke("restore", snapshot, restored, "--sha256", sha)
        assert invoke("export", restored) == result
        assert invoke("doctor", restored)["database"]["runs"] == 2
        # Supplemental observations never qualify the ordinary gated claims.
        assert all(g["status"] != "Verified" for g in result["gates"])
        print("Installed 2.2 run, historical export, backup and restore passed")


if __name__ == "__main__":
    run(*map(str, sys.argv[1:]))
