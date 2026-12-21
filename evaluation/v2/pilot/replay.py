"""Replay the four pilot submissions in fresh directories outside the source tree."""

import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
LEGACY = "65786c2ce780295100743848bf5ad63809bfb687"
STEPS = {
    "A": [("--pause-after", "2"), (), ("--audit",)],
    "B": [(), (), ("--replay",)],
    "C": [("pause",), ("resume",), ("replay",)],
    "D": [("--pause",), ("--audit-only",), ("--resume",), ("--audit-only",)],
}


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def environment():
    env = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONSAFEPATH"):
        env.pop(name, None)
    home = Path(env.get("SR_HOME", REPO.parent / "stateright-frontends")).resolve()
    if not (home / "tools/evidence.py").is_file():
        raise ValueError("set SR_HOME to a Stateright Frontends checkout")
    env.update(SR_HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
    for key, default in (("SCOUT_ENGINE", "stateright-engine"), ("SCOUT_UPSTREAM", "stateright-upstream")):
        exe = shutil.which(env.get(key, default))
        if not exe:
            raise ValueError(f"set {key} or add {default} to PATH")
        env[key] = str(Path(exe).resolve())
    return env


def replay(root, wheel, candidate_version="2.0.0rc1"):
    env = environment()
    root.mkdir(parents=True, exist_ok=False)
    archive = subprocess.check_output(
        ["git", "archive", "--format=zip", LEGACY, "scout"], cwd=REPO)
    with ZipFile(BytesIO(archive)) as legacy:
        legacy.extractall(root / "legacy")
    subprocess.run([sys.executable, "-m", "evaluation.v2", "export", root / "inputs",
                    "--split", "heldout"], cwd=REPO, env=env, check=True)

    rc_python = sys.executable
    if wheel:
        venv = root / "rc"
        subprocess.run([sys.executable, "-I", "-m", "venv", venv], env=env, check=True)
        rc_python = venv / "bin/python"
        subprocess.run([rc_python, "-I", "-m", "pip", "--isolated", "install", "--no-index",
                        "--no-deps", wheel], env=env, check=True, stdout=sys.stderr)
    # Use isolated mode to avoid importing the source tree in place of the RC.
    subprocess.run([rc_python, "-I", "-B", "-c", "from importlib.metadata import version; "
                    "import scout.batch; print(version('property-scout'))"],
                   cwd=root, env=env, check=True, stdout=sys.stderr)

    provenance = dict(legacy=LEGACY, candidate_version=candidate_version, wheel_sha256=digest(wheel) if wheel else None,
                      engines={key: digest(Path(env[key])) for key in ("SCOUT_ENGINE", "SCOUT_UPSTREAM")},
                      solvers={})
    paths = []
    for arm, steps in STEPS.items():
        work = root / arm
        work.mkdir()
        script = work / "solve.py"
        shutil.copyfile(HERE / arm / "solve.py", script)
        # Keep the four historical submissions unchanged in Git. The only
        # adaptation for a later wheel is the explicit package version guard.
        if arm in "CD" and candidate_version != "2.0.0rc1":
            old = script.read_text(encoding="utf-8")
            if 'version("property-scout") == "2.0.0rc1"' not in old:
                raise ValueError("unexpected archived version guard")
            script.write_text(old.replace("2.0.0rc1", candidate_version), encoding="utf-8")
        provenance["solvers"][arm] = digest(script)
        child = env.copy()
        command = [rc_python if arm in "CD" else sys.executable, "-I", "-B"]
        if arm == "B":
            # No site-packages. Load only the archived Scout and the standard library.
            child["PYTHONPATH"] = str(root / "legacy")
            command = [sys.executable, "-S", "-B"]
        with (work / "replay.log").open("x") as log:
            for step in steps:
                print(arm, *step, file=sys.stderr)
                subprocess.run([*command, script, *step], cwd=work, env=child, check=True,
                               stdout=log, stderr=subprocess.STDOUT)
            if arm == "D":
                reviewer = HERE / arm / "independent_review.py"
                provenance["independent_review_sha256"] = digest(reviewer)
                subprocess.run([sys.executable, "-I", "-B", reviewer], cwd=work, env=child,
                               check=True, stdout=log, stderr=subprocess.STDOUT)
        paths.append(work / "results.json")

    (root / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    report = subprocess.run([sys.executable, "-m", "evaluation.v2.score", *paths],
                            cwd=REPO, env=env, stdout=subprocess.PIPE)
    if report.returncode in (0, 1) and report.stdout:
        (root / "score.json").write_bytes(report.stdout)
        sys.stdout.buffer.write(report.stdout)
    return report.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New working directory")
    parser.add_argument("--wheel", type=Path, help="RC wheel to install offline, defaults to installed RC")
    parser.add_argument("--candidate-version", default="2.0.0rc1", choices=["2.0.0rc1", "2.0.0rc2", "2.0.0"])
    args = parser.parse_args()
    try:
        return replay(args.destination.resolve(), args.wheel.resolve() if args.wheel else None, args.candidate_version)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(f"{error} (see any replay.log under {args.destination})")


if __name__ == "__main__":
    raise SystemExit(main())
