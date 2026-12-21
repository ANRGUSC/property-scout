"""Matched CPU comparison for the archived operator's cumulative approvals."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import resource
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILOT = HERE.parent / "v2/pilot/B/solve.py"
BASE = "65786c2ce780295100743848bf5ad63809bfb687"
PREDICTIONS = "92a013d22224adb1265bef0b544d39e705bf3aa073df622161b40366bbeed99f"
ARMS = ("original", "candidate", "partition")
SIZES = (1, 1, 1, 8, 48)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cpu(child=False):
    record = resource.getrusage(resource.RUSAGE_CHILDREN if child else resource.RUSAGE_SELF)
    return record.ru_utime + record.ru_stime


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def prepare(root):
    from . import capture, oracle

    require(digest(HERE / "predictions.json") == PREDICTIONS and
            oracle.predictions() == json.loads((HERE / "predictions.json").read_bytes()),
            "oracle drift")
    requirements = []
    for name, goal in (("post", "present"), ("progress", ["eventually", "empty"])):
        formula = ["always", ["implies", "push", ["next", goal]]]
        requirements.append(dict(id=name, kind="ltl", trigger="push", statement=json.dumps(formula),
                                 formula=formula, reference="growth/" + name))
    requirements.append(dict(id="possible", kind="recover", trigger="present", formula="empty",
                             statement="Return to empty is possible", reference="growth/possible"))
    models = []
    for n in range(1, 49):
        graph = capture.graph(n)
        require(encode(graph) == encode(oracle.graph(n)), f"graph {n}")
        key = f"cap{n:02d}"
        path = root / f"{key}.json"
        path.write_bytes(encode(graph))
        models.append(dict(id=key, path=path.name, machine="deque", configuration=key,
                           representation="python", bounds=f"capacity {n}",
                           revision="sha256:"+digest(Path(capture.__file__)), sha256=digest(path)))
        manifest = dict(schema="scout-campaign/1", component="deque",
                        models=list(reversed(models)), requirements=requirements)
        (root / f"{n}.json").write_bytes(encode(manifest))


def worker(arm, step, source, root, inputs):
    import judge
    import work
    from scout import engine

    require(Path(engine.__file__).resolve() == source / "scout/engine.py", "wrong client")
    now = lambda: cpu() + cpu(True)
    sums = dict(engine_cpu=0, engine_wall=0, checker_queries=0, calls=0, review_cpu=0)
    starts, rows = [], []
    if arm == "candidate":
        from scout import portable, project
        checker = portable
        run = project.run

        def submit(*args, **kwargs):
            starts.append(now())
            return run(*args, **kwargs)
        project.run = submit
    else:
        checker = engine
    invoke = checker.run

    def metered(graph, jobs, *args, **kwargs):
        if arm != "candidate":
            starts.append(now())
        stamp, start = now(), monotonic()
        result = invoke(graph, jobs, *args, **kwargs)
        sums["engine_cpu"] += now() - stamp
        sums["engine_wall"] += monotonic() - start
        sums["checker_queries"] += len(result)
        sums["calls"] += 1
        return result
    checker.run = metered

    def report(revision, submitted, answers):
        before = now()
        replays = judge.audit(answers)
        require(replays == len(answers) == revision * step, "incomplete revision")
        require(len(starts) == len(submitted), "submission mismatch")
        sums["review_cpu"] += now() - before
        rows.append(dict(cpu=now(), starts=list(starts), submitted=submitted, audited=len(answers),
                         replays=replays, evidence_sha256=sha256(encode(answers)).hexdigest()))
        starts.clear()

    work.run(arm, root, [inputs / f"{n}.json" for n in range(step, 49, step)], report)
    print(json.dumps(dict(rows=rows, **sums)))


def score(arm, step, record, cutoff):
    seen = set()
    total = completed = 0
    previous = 0
    for i, row in enumerate(record["rows"], 1):
        n = i * step
        require(row["audited"] == row["replays"] == n, "bad revision count")
        first = 1 if arm == "original" else n-step+1
        require(sorted(row["submitted"]) == [f"cap{j:02d}" for j in range(first, n+1)],
                "unexpected model schedule")
        for name, stamp in zip(row["submitted"], row["starts"], strict=True):
            require(previous <= stamp <= row["cpu"], "nonmonotonic events")
            previous = stamp
            if stamp <= cutoff:
                total += 1
                seen.add(name)
        previous = row["cpu"]
        if previous <= cutoff:
            completed = n
    require(len(record["rows"]) * step == 48 and previous <= record["cpu"] + .001,
            "missing approval or invalid CPU")
    return dict(validated=3*completed, submissions=total, duplicates=total-len(seen))


def compare(records, step):
    pairs = {}
    for baseline in ("original", "partition"):
        limit = min(records[k]["cpu"] for k in (baseline, "candidate"))
        left, right = [score(a, step, records[a], limit) for a in (baseline, "candidate")]
        pairs[baseline] = dict(baseline=left, candidate=right, budget=limit,
                               gain=(right["validated"]/left["validated"]-1 if left["validated"] else None),
                               saved=(1-right["duplicates"]/left["duplicates"] if left["duplicates"] else None))
    return pairs


def aggregate(rounds):
    require(len(rounds) == len(SIZES), "round count")
    for i, (step, row) in enumerate(zip(SIZES, rounds)):
        require(row["step"] == step and tuple(row["order"]) == ARMS[i%3:]+ARMS[:i%3], "order")
        require(compare(row["records"], step) == row["comparisons"], "incorrect costs")
    def summarise(arm, field):
        values = [r["comparisons"][arm][field] for r in rounds[:3]]
        return median(values) if None not in values else None
    return {a: {f: summarise(a, f) for f in ("gain", "saved")} for a in ("original", "partition")}


def run(root):
    root.mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir()
    preparation = cpu()
    prepare(inputs)
    shared_cpu = cpu() - preparation
    old = root / "legacy"
    archive = subprocess.check_output(["git", "archive", "--format=zip", BASE, "scout"], cwd=ROOT)
    with ZipFile(io.BytesIO(archive)) as z:
        z.extractall(old)
    rounds = []
    for i, step in enumerate(SIZES):
        arms = ARMS[i%3:] + ARMS[:i%3]
        records = {}
        for arm in arms:
            source = ROOT if arm == "candidate" else old
            with TemporaryDirectory(dir=root) as tmp:
                folder = Path(tmp)
                env = dict(os.environ, PYTHONPATH=str(source), PYTHONPYCACHEPREFIX=str(folder/"empty"),
                           TMPDIR=tmp)
                env.pop("PYTHONSAFEPATH", None)
                stamp, wall = cpu(True), monotonic()
                proc = subprocess.run([sys.executable, "-S", "-B", HERE/"measure.py", "--worker",
                                       arm, str(step), source, folder, inputs], env=env, cwd=folder,
                                      capture_output=True, timeout=600)
                used, elapsed = cpu(True) - stamp, monotonic() - wall
                (root / f"{i}-{arm}.log").write_bytes(proc.stdout+proc.stderr)
                require(proc.returncode == 0, proc.stderr.decode()[-1000:])
                records[arm] = dict(json.loads(proc.stdout), cpu=used, wall=elapsed)
                print(i, arm, used, flush=True)
        result = dict(order=arms, step=step, records=records, comparisons=compare(records, step))
        (root/f"{i}.json").write_bytes(encode(result))
        print(result["comparisons"], flush=True)
        rounds.append(result)
    return dict(base=BASE, pilot_sha256=digest(PILOT), predictions=PREDICTIONS,
                shared_cpu=shared_cpu, rounds=rounds, medians=aggregate(rounds),
                sources={p.name:digest(p) for p in HERE.glob("*.py")})


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2], int(sys.argv[3]), *map(Path, sys.argv[4:]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("file", type=Path)
        parser.add_argument("--run", type=Path)
        args = parser.parse_args()
        if args.run:
            result = run(args.run.resolve())
            with args.file.open("xb") as stream:
                stream.write(encode(result)+b"\n")
        result = json.loads(args.file.read_bytes())
        require(result["predictions"] == PREDICTIONS and result["base"] == BASE and
                result["pilot_sha256"] == digest(PILOT) and result["medians"] == aggregate(result["rounds"]),
                "mismatched study")
        print(result["medians"])
