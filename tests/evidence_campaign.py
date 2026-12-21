"""End-to-end Frontends recording import and branching requirements."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from scout.adapters import fingerprint


def check(exe, root, manifest, models):
    proof = root / "ledger.json"
    path = root / "campaign.json"
    path.write_text(json.dumps(manifest))
    cmd = [exe, "campaign", str(path), "-o", str(proof)]
    for name in models:
        cmd += ["--model", name]
    subprocess.run(cmd, cwd=root, check=True, timeout=120)
    return json.loads(proof.read_bytes())


def main(exe, queue_example):
    frontend = Path(os.environ["SR_HOME"])
    native = Path(os.environ["SCOUT_ENGINE"]).parent
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        evidence = root / "counter.json"
        subprocess.run(
            [sys.executable, str(frontend / "python/lab.py"), "counter", "both", "1"],
            cwd=root, env=dict(os.environ, SR_RECORD=str(evidence),
                              PATH=str(native) + os.pathsep + os.environ["PATH"]),
            check=True, timeout=120,
        )
        pinned = json.loads(evidence.read_bytes())
        manifest = dict(schema="scout-campaign/1", component="Frontends counter lab",
                        models=[dict(id="counter", path=evidence.name, sha256=fingerprint(pinned),
                                     revision="frontends/v0.3.0:counter",
                                     bounds="counter teaching lab; allow fourth increment")],
                        requirements=[dict(id="limit", reference="Frontends counter lab",
                                           statement="The count never exceeds three.",
                                           formula=["always", "safe"])])
        actual = check(exe, root, manifest, ["counter"])
        row, = actual["cells"]
        assert row["status"] == "Violated" and row["result"]["trace"]
        assert row["evidence_sha256"] == fingerprint(pinned)

        src = Path(queue_example)
        switched = json.loads(src.read_bytes())
        for model in switched["models"]:
            (root / model["path"]).write_bytes((src.parent / model["path"]).read_bytes())
        switched["requirements"].append(
            dict(id="recovers", reference="bounded recovery control",
                 statement="Every reachable modeled state can reach an empty queue.",
                 kind="recover", formula="empty", trigger="stopped"))
        checked = check(exe, root, switched, ["drain", "stalled"])
        assert checked["backend"] == "mixed" and set(checked["engines"]) == {"ltl", "recover"}
        actual = {(x["model"], x["status"], x["result"]["trap_states"])
                  for x in checked["cells"] if x["requirement"] == "recovers"}
        assert actual == {("drain", "Verified", 0), ("stalled", "Violated", 2)}
        print("native Frontends recording imported; branching verdict and trap oracle agree")


if __name__ == "__main__":
    main(*sys.argv[1:])
