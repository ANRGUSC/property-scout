"""Recreate automatic experiments in fresh directories. No source edits in checkouts."""

import json, sys, subprocess, tempfile, shutil
from pathlib import Path
from scout.__main__ import read, write

CASES = {
    "raft": (
        "f35a02212416d045c574e30aa59d4b07c4b8d732",
        "raft.go",
        "defer traceCommit(r)",
        "defer traceCommit(r)\n\tif r.raftLog.lastIndex() >= 3 { return false }",
        {"recovery": 112, "storage-fault": 112},
    ),
    "espnow-protocols-rust": (
        "f54dda2aa9d5f9e83ceffd600c61083a43621aaf",
        "protocols/two-phase-commit/src/transition.rs",
        "let commit = p && q && r;",
        "let commit = p || q || r;",
        {"reliable": 182, "loss": 334},
    ),
    "sdde": (
        "a209f15ee157b230966ea9afb201d1064857aca8",
        "model-check/src/kernel.rs",
        "s.seller_paid = 5 + 2;",
        "s.seller_paid = 5 + 1;",
        {"off": 15, "on": 18},
    ),
}


def require(test, msg):
    if not test:
        raise RuntimeError(msg)


def experiment(root, dest):
    dest.mkdir(parents=True, exist_ok=False)
    table = {}
    for name, (revision, file, old, new, sizes) in CASES.items():
        repo = root / name

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(repo), *args], text=True
            ).strip()

        require(
            git("rev-parse", "HEAD") == revision and not git("status", "--porcelain"),
            "expected clean " + name + " at " + revision,
        )
        baseline = dest / name

        def trial(path, out, flags, expect):
            cmd = [
                sys.executable,
                "-m",
                "scout",
                "analyze",
                str(path),
                "-o",
                str(out),
                *flags,
            ]
            result = subprocess.run(cmd, timeout=420)
            require(result.returncode == expect, str(cmd))
            data = read(out / "summary.json")
            require(all(not rec["inconclusive"] for rec in data), "inconclusive")
            return data

        clean = trial(repo, baseline, ["--storage-fault"] if name == "raft" else [], 0)
        require(
            {s["scenario"]: s["states"] for s in clean} == sizes,
            "reference state count",
        )
        if name != "sdde":
            require(clean[-1]["top_hits"] > 0, "expected environmental distinction")
        flags = ["--baseline", str(baseline), "--fail-on-change"]
        same = trial(repo, dest / (name + "-control"), flags, 0)
        require(
            all(
                s["changed"] == 0 and s["graph"] == clean[i]["graph"]
                for i, s in enumerate(same)
            ),
            "control failed",
        )
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d) / name
            shutil.copytree(
                repo,
                copy,
                ignore=shutil.ignore_patterns(".git", "target", "node_modules"),
            )
            f = copy / file
            src = f.read_text()
            require(src.count(old) == 1, "mutation location changed")
            f.write_text(src.replace(old, new))
            changed = trial(copy, dest / (name + "-changed"), flags, 1)
        require(all(s["changed"] > 0 for s in changed), "no exercised regression")
        table[name] = dict(
            revision=revision, baseline=clean, unchanged=same, source_change=changed
        )
    write(dest / "evidence.json", table)
    print("All three source changes distinguished. All unchanged controls passed.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("python3 integration.py PARENT_OF_CHECKOUTS FRESH_OUTPUT")
    experiment(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
