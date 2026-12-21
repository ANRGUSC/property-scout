"""Record bounded containers from fresh command histories.

Run python -m evaluation.real.capture NEW_DIR with g++ and rustc on PATH.
No transition is inferred from a policy name. The ordered contents are assumed
to be the complete state. Repeated observations test that assumption within
the sampled depth, they cannot exclude hidden state beyond that depth.
"""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
SOURCES = {"py": "py_impl.py", "cpp": "cpp_impl.cpp", "rust": "rust_impl.rs"}
ORDERS = ("fifo", "lifo", "ascending", "descending", "refresh")
OVERFLOWS = ("reject", "front", "back", "reset")
CASES = [(f"{order}_{overflow}", cap) for order, overflow, cap in
         itertools.product(ORDERS, OVERFLOWS, (1, 2, 3))]
KEYS = ("A", "B", "C")
ACTIONS = dict(zip("ABCTX", (*KEYS, "take", "clear")))
WORDS = ["".join(word) for n in range(5) for word in itertools.product(ACTIONS, repeat=n)]
STATE = ["empty", "nonempty", *(f"{p}{k}" for p in ("has", "min", "pos1", "pos2", "pos3")
                                for k in KEYS)]
STEP = [*ACTIONS.values(), "offer", "takeNonempty", *("removed" + k for k in KEYS)]
ATOMS = {**dict.fromkeys(STATE, "state"), **dict.fromkeys(STEP, "step")}


def requirements():
    def each(predicate):
        a, b, c = map(predicate, KEYS)
        return ["and", a, ["and", b, c]]

    def claim(name, statement, trigger, consequent, kind="ltl"):
        formula = (["always", ["implies", trigger, consequent]]
                   if kind == "ltl" else consequent)
        return dict(id=name, statement=statement, trigger=trigger, formula=formula,
                    kind=kind, reference="Container contract / " + name)

    return [
        claim("keepsA", "After offering A, the container holds A.", "A", ["next", "hasA"]),
        claim("takesMin", "A nonempty take returns the smallest pre-state key.",
              "takeNonempty", each(lambda k: ["implies", "min" + k, "removed" + k])),
        claim("keepsOld", "An offer preserves every distinct pre-state key.",
              "offer", each(lambda k: ["implies", "has" + k, ["next", "has" + k]])),
        claim("clears", "After clear, the container is empty.", "clear", ["next", "empty"]),
        claim("drain", "Every reachable state has a path to empty.",
              "nonempty", "empty", "recover"),
    ]


def observation(value, cap, word):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"expected [state, removed] for {word!r}")
    state, removed = value
    if (not isinstance(state, list) or len(state) > cap or any(k not in KEYS for k in state)
            or (removed is not None and (removed not in KEYS or not word.endswith("T")))
            or (not word and state)):
        raise ValueError(f"invalid observation for {word!r}: {value!r}")
    return tuple(state), removed


def state_truth(state):
    if not state:
        return ["empty"]
    return sorted(["nonempty", "min" + min(state), *("has" + k for k in set(state)),
                   *(f"pos{i}{k}" for i, k in enumerate(state, 1))])


def step_truth(before, action, removed):
    truth = [action]
    if action in KEYS:
        truth.append("offer")
    if action == "take" and before:
        truth.append("takeNonempty")
    if removed is not None:
        truth.append("removed" + removed)
    return sorted(truth)


def graph(history, cap):
    """Assign IDs in first-observation order, keeping parallel actions and self loops."""
    seen = {}
    ids = {}
    edges = {}
    for word, raw in zip(WORDS, history, strict=True):
        result = observation(raw, cap, word)
        after, _ = result
        seen[word] = after
        ids.setdefault(after, len(ids))
        if word:
            edge = seen[word[:-1]], ACTIONS[word[-1]]
            if edges.setdefault(edge, result) != result:
                raise ValueError(f"history-dependent transition {edge} at {word}")
    rows = []
    for before in ids:
        actions = []
        for action in ACTIONS.values():
            if (before, action) not in edges:
                raise ValueError(f"incomplete closure at {before} on {action}")
            after, removed = edges[before, action]
            actions.append(dict(name=action, to=ids[after],
                                truth=step_truth(before, action, removed)))
        rows.append(dict(truth=state_truth(before), actions=actions))
    return dict(format="scout/1", initial=[0], atoms=ATOMS, mode="Terminal", rows=rows)


def batch(command):
    requests = [f"{policy} {cap} {word or '-'}\n".encode("ascii")
                for policy, cap in CASES for word in WORDS]

    def run(lines):
        output = subprocess.run(command, input=b"".join(lines), stdout=subprocess.PIPE,
                                check=True, timeout=120).stdout.splitlines()
        if len(output) != len(requests):
            raise ValueError(f"expected {len(requests)} replies, got {len(output)}")
        return output

    first = run(requests)
    second = run(reversed(requests))
    for request, left, right in zip(requests, first, reversed(second), strict=True):
        if left != right:
            raise ValueError(f"inconsistent runs for {request.decode().strip()}")
    return [json.loads(line.decode("ascii")) for line in first]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")), encoding="ascii")
    return digest(path)


def prepare(runtime, build):
    source = ROOT / SOURCES[runtime]
    compiler, flags = {"py": (sys.executable, []), "cpp": ("g++", ["-std=c++17", "-O2"]),
                       "rust": ("rustc", ["--edition=2021", "-O"])}[runtime]
    version = subprocess.check_output([compiler, "--version"], text=True, timeout=30).strip()
    info = dict(source=source.name, sha256=digest(source), version=version, flags=flags)
    if runtime == "py":
        return [compiler, str(source)], info
    exe = build / runtime
    subprocess.run([compiler, *flags, str(source), "-o", str(exe)], check=True, timeout=120)
    return [str(exe)], info


def capture(dest):
    dest.mkdir(parents=True, exist_ok=False)
    histories = dest / "histories"
    histories.mkdir()
    provenance = dict(capture_sha256=digest(Path(__file__)), runtimes={}, histories={},
                      alphabet=ACTIONS, max_depth=4, histories_per_model=len(WORDS),
                      passes=["length then product order ABCTX", "reverse batch"])
    models = []
    with tempfile.TemporaryDirectory() as tmp:
        for runtime in SOURCES:
            command, info = prepare(runtime, Path(tmp))
            provenance["runtimes"][runtime] = info
            values = batch(command)
            for index, (policy, cap) in enumerate(CASES):
                name = f"{runtime}_{policy}_{cap}"
                path = name + ".json"
                history = values[index * len(WORDS):(index + 1) * len(WORDS)]
                packet = graph(history, cap)
                provenance["histories"][name] = write(histories / path, history)
                models.append(dict(id=name, path=path, machine=policy, representation=runtime,
                                   configuration=f"cap{cap}", revision="sha256:" + info["sha256"],
                                   bounds=f"capacity {cap}, keys A B C, actions A B C take clear",
                                   sha256=write(dest / path, packet)))
    write(dest / "provenance.json", provenance)
    write(dest / "campaign.json", dict(schema="scout-campaign/1", component="Bounded containers",
                                       models=models, requirements=requirements()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_dir", type=Path)
    capture(parser.parse_args().new_dir)
