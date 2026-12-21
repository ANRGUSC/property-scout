"""Replay both scheduler policies on every enabled history through five actions."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from scout.explore import Exploration
from scout.fidelity import measure, verify

from . import reproduce

FIELDS = ("urgent", "regular", "served_urgent")
ACTIONS = ("SubmitUrgent", "SubmitRegular", "Dispatch")


def _snapshots(export):
    """Read all three key fields, including false values omitted by projection."""
    snapshots = []
    for line in export.splitlines():
        tag, index, values = line.split("\t")
        if tag == "A":
            continue
        if tag != "S" or index != str(len(snapshots)):
            raise ValueError("unexpected scheduler state index")
        key = {}
        for field, text in zip(FIELDS, values.split(","), strict=True):
            if text not in (field + "=true", field + "=false"):
                raise ValueError("unexpected scheduler state field")
            key[field] = text == field + "=true"
        snapshots.append(key)
    return snapshots


class History:
    """The probe accepts only a policy and a concrete action sequence."""

    def __init__(self, binary, policy):
        self.command = [str(binary), policy]
        self.path = []
        self.observation = self._probe()

    def observe(self):
        return self.observation

    def _probe(self):
        proc = subprocess.run([*self.command, *self.path], capture_output=True,
                              text=True, check=True, timeout=5)
        tokens = proc.stdout.split()
        if len(tokens) != 6 or set(tokens) - {"true", "false"}:
            raise ValueError("unexpected scheduler probe output")
        flags = [token == "true" for token in tokens]
        key = dict(zip(FIELDS, flags[:3], strict=True))
        states = [name + "=true" for name, yes in key.items() if yes]
        enabled = [name for name, yes in zip(ACTIONS, flags[3:], strict=True) if yes]
        return key, states, enabled

    def transition(self, label):
        self.path.append(label)
        self.observation = self._probe()
        key, _, _ = self.observation
        # The concrete reducer returns Some(next_state) for enabled actions.
        return key, ["do " + label]


def _receipt(root, binary, policy, setting):
    graph = json.loads((root / "staged" / "models" / f"{policy}.json").read_bytes())
    raw = (root / "generated" / setting / "snapshots.txt").read_text(encoding="utf-8")
    model = Exploration(graph, _snapshots(raw), [], 0)
    return measure(model, lambda: History(binary, policy), History.observe, History.transition,
                   depth=5, max_prefixes=100, max_calls=1000)


def run(destination, backend="portable"):
    root = Path(destination).resolve()
    campaign = reproduce.run(root, backend)
    probe = root / "probe.rs"
    shutil.copyfile(Path(__file__).with_name(probe.name), probe)
    summaries = {}
    with TemporaryDirectory() as tmp:
        binary = Path(tmp) / "probe"
        subprocess.run(["rustc", "--edition=2021", "-C", "overflow-checks=yes",
                        str(probe), "-o", str(binary)], check=True, timeout=30)
        for policy, setting in (("urgent", "off"), ("regular", "on")):
            receipt = _receipt(root, binary, policy, setting)
            with (root / f"{policy}.json").open("x", encoding="utf-8") as stream:
                json.dump(receipt, stream, sort_keys=True, indent=2)
                stream.write("\n")
            summaries[policy] = verify(receipt)
    return dict(run_id=campaign["run_id"], fidelity=summaries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="fresh output directory")
    parser.add_argument("--backend", choices=("portable", "dual"), default="portable")
    args = parser.parse_args()
    result = run(args.destination, args.backend)
    print(json.dumps(result, indent=2))
    if any(check["status"] != "pass" for check in result["fidelity"].values()):
        raise SystemExit(1)
