"""Check the committed freeze before exporting exercises or measuring anything."""

from hashlib import sha256
import json
from pathlib import Path

from scout.adapters import fingerprint

from . import fixtures, oracle


FROZEN_PATH = Path(__file__).with_name("frozen.json")
FROZEN_SHA256 = "eeefc3ca7f66fa6599f69e3ca2180bb3760916a208976ba4c56421219d9ae28f"


def verify():
    data = FROZEN_PATH.read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != FROZEN_SHA256:
        raise ValueError("unrecognized benchmark freeze")
    frozen = json.loads(data)
    current = {}
    for machine in fixtures.MACHINES:
        manifest, _ = fixtures.task(machine)
        current[machine.name] = dict(
            family=machine.family,
            split="heldout" if machine.name in fixtures.HELDOUT else "dev",
            manifest_sha256=fingerprint(manifest),
            expected=oracle.answers(fixtures.assignments(machine)))
    if current != frozen:
        raise ValueError("manifest, split or oracle changed since the freeze")
    return frozen


def charters(destination, split):
    """Write the evaluator's answer keys separately from the public exercises."""
    frozen = verify()
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    for machine in fixtures.machine_set(split):
        expected = frozen[machine.name]["expected"]
        targets = [
            dict(machine=machine.name, representation="finite-table", configuration=label,
                 requirement=req["id"], model=label, in_scope=True,
                 expected=expected[label][req["id"]], requirement_sha256=fingerprint(req))
            for label in expected for req in fixtures.requirements(machine)
        ]
        roles = fixtures.assignments(machine)
        reasons = {
            "shortcut": f"The request leads directly to {machine.shortcut}.",
            "retry": f"The edge '{machine.retry}' enables an infinite delay.",
            "stop": f"The edge '{machine.stop}' reaches a terminal non-goal.",
        }
        for target in targets:
            if target["expected"] == "Violated":
                target["reason"] = reasons[roles[target["model"]]]
        charter = dict(schema="scout-charter/1", component=machine.name,
                       reference=f"contract.md#{machine.name}", targets=targets)
        folder = root / machine.name
        folder.mkdir()
        fixtures.save(folder / "charter.json", charter)
