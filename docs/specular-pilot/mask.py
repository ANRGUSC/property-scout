import json, secrets, re
from pathlib import Path

key = Path("key.json")
if not key.exists():
    arms = ["scout", "specular"]
    if secrets.randbits(1):
        arms.reverse()
    key.write_text(json.dumps(dict(zip("XY", arms))))
for arm, name in json.loads(key.read_text()).items():
    rows = []
    for c in json.loads(Path("blind/cases.json").read_text()):
        d = Path("raw") / c["id"]
        status = (d / (name + ".status")).read_text()
        path = []
        verdict = "unknown"
        if name == "scout" and status == "0":
            data = json.loads((d / "scout.log").read_text())
            verdict = {"Verified": "holds", "Violated": "violated"}.get(
                data["verdict"], "unknown"
            )
            if verdict == "violated":
                t = data["trace"]
                path = [t["start"]] + [a["to"] for a in t["prefix"] + t["cycle"]]
        if name == "specular" and status in {"0", "12"} and (d / "checker.log").is_file():
            log = (d / "checker.log").read_text()
            if (
                status == "0"
                and "Model checking completed. No error has been found." in log
            ):
                verdict = "holds"
            if status == "12" and "Invariant Safe is violated." in log:
                verdict = "violated"
                path = list(map(int, re.findall(r"^x = (\d+)$", log, re.M)))
        for i, s in enumerate(path):
            if all(c["states"][s] == x for x in c["excluded"]):
                path = path[: i + 1]
                break
        rows.append(dict(case=c["id"], verdict=verdict, path=path))
    Path("blind/" + arm + ".json").write_text(json.dumps(rows, indent=2) + "\n")
