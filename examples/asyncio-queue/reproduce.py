"""Exercise the unmodified CPython asyncio queue APIs in bounded serial states.

The intentionally wrong backend is CPython's LifoQueue asked to satisfy a FIFO
contract. This is a negative control, not a defect in the LIFO implementation.
"""
import asyncio
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

from scout.adapters import fingerprint, graph


def build(cls):
    def successors(state):
        contents, ok = state
        if not ok:
            return
        for action in ("put:A", "put:B", "get"):
            q = cls(2)
            # Recover a native queue from the abstract ordered contents. In
            # both classes we observe order externally via public reads.
            for item in (reversed(contents) if cls is asyncio.LifoQueue else contents):
                q.put_nowait(item)
            before = q.qsize()
            want_accepted = len(contents) < 2 if action.startswith("put:") else bool(contents)
            accepted = False
            item = None
            if action.startswith("put:"):
                try:
                    q.put_nowait(action[-1])
                    accepted = True
                except asyncio.QueueFull:
                    pass
                expected = contents + (action[-1],) if want_accepted else contents
            else:
                try:
                    item = q.get_nowait()
                    accepted = True
                except asyncio.QueueEmpty:
                    pass
                expected = contents[1:] if want_accepted else contents
            after = q.qsize()
            outcome = []
            while not q.empty():
                outcome.append(q.get_nowait())
            valid = (
                accepted == want_accepted
                and before == len(contents)
                and tuple(outcome) == expected
                and after == len(expected)
                and (action != "get" or not want_accepted or item == contents[0])
            )
            yield action, (tuple(outcome), valid)

    return graph([((), True)], successors, {"valid": lambda s: s[1]},
                 {"get_call": lambda _, a, __: a == "get"})


def main(exe):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        variants = []
        for typ in (asyncio.Queue, asyncio.LifoQueue):
            name = typ.__name__
            packet = build(typ)
            (root / f"{name}.json").write_text(json.dumps(packet))
            variants.append(dict(id=name, path=f"{name}.json", sha256=fingerprint(packet),
                                 bounds="capacity two, values A and B, serial nonblocking calls",
                                 revision=f"{platform.python_implementation()} {platform.python_version()}"))
        spec = dict(schema="scout-campaign/1", component="asyncio.Queue serial FIFO contract",
                    models=variants,
                    requirements=[dict(id="fifo", statement="Nonblocking operations preserve FIFO order and capacity.",
                                       reference="https://docs.python.org/3/library/asyncio-queue.html#asyncio.Queue",
                                       formula=["always", "valid"], trigger="get_call")])
        manifest = root / "campaign.json"
        report = root / "report.json"
        manifest.write_text(json.dumps(spec))
        subprocess.run([exe, "campaign", str(manifest), "-o", str(report),
                        "--model", "Queue", "--model", "LifoQueue"],
                       cwd=root, timeout=120, check=True)
        result = json.loads(report.read_bytes())
        actual = {r["model"]: r for r in result["cells"]}
        assert actual["Queue"]["status"] == "Verified"
        assert actual["LifoQueue"]["status"] == "Violated" and actual["LifoQueue"]["result"]["trace"]
        print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])
