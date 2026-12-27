from pathlib import Path
import json, os, subprocess, sys, signal

root = Path.cwd()
subprocess.run(["sha256sum", "-c", "freeze.sha256"], check=True)
for repo, rev in [
    ("specular", "17c64ad05a3e9980fe8f6cc075b54dddbde6099c"),
    ("scout-repo", "35ce3be0c32b2db896f17cb161ff702d1303c334"),
]:
    assert (
        subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "HEAD"], text=True
        ).strip()
        == rev
    )
os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
os.environ["PYTHONPATH"] = str(root / "scout-repo")
os.environ["SPECULAR_TLC_BACKEND"] = "tlc"
for case in json.loads(Path("blind/cases.json").read_text()):
    d = root / "raw" / case["id"]
    d.mkdir(parents=True)
    states = case["states"]
    edges = case["edges"]
    denied = case["excluded"]
    g = {
        "format": "scout/1",
        "mode": "Tlc",
        "initial": [0],
        "atoms": dict.fromkeys(states, "state"),
        "rows": [
            dict(
                truth=[states[i]],
                actions=[dict(name="choose" + str(t), to=t, truth=[]) for t in ts],
            )
            for i, ts in enumerate(edges)
        ],
    }
    f = denied[0] if len(denied) == 1 else ("and", *denied)
    (d / "model.py").write_text(
        "from scout.portable import run\nimport json\ng="
        + repr(g)
        + "\njob="
        + repr((("always", ("not", f)), ()))
        + "\nprint(json.dumps(run(g,[job],seconds=60)[job]))\n"
    )
    lines = ["---- MODULE Toy ----", "VARIABLE x", "Init == x = 0", "Next =="]
    for i, ts in enumerate(edges):
        lines.append(
            r"    \/ (x = %d /\ x\u0027 \in {%s})"
            % (i, ",".join(map(str, sorted(set(ts + [i])))))
        )
    lines += [
        "Safe == ~("
        + r" /\ ".join("x = " + str(states.index(n)) for n in denied)
        + ")",
        "====",
    ]
    (d / "Toy.tla").write_text("\n".join(lines).replace(r"\u0027", "'") + "\n")
    (d / "Toy.cfg").write_text("INIT Init\nNEXT Next\nINVARIANT Safe\n")
    for n, cmd in [
        ("scout", [sys.executable, "model.py"]),
        (
            "specular",
            [
                str(root / "specular/scripts/tlc/run_model_check.sh"),
                "-s",
                "Toy.tla",
                "-c",
                "Toy.cfg",
                "-m",
                "512M",
                "-M",
                "512M",
                "-w",
                "1",
                "-t",
                "1",
                "-o",
                "checker.log",
            ],
        ),
    ]:
        with (d / (n + ".log")).open("w") as out:
            try:
                p = subprocess.Popen(
                    cmd, cwd=d, stdout=out, stderr=subprocess.STDOUT, start_new_session=True
                )
            except OSError as error:
                print(error, file=out)
                status = "launch-error"
            else:
                try:
                    status = p.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
                    status = "timeout"
        (d / (n + ".status")).write_text(str(status))
        print(case["id"], n, status, flush=True)
