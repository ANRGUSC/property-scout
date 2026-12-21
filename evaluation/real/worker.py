"""One disposable process. No oracle, expected verdicts or score access."""

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time

from scout import campaign, project

EXIT = 91


def cpu():
    own = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return sum(r.ru_utime + r.ru_stime for r in (own, children))


def orders(manifest):
    groups = {}
    for m in manifest["models"]:
        groups.setdefault(m["machine"], []).append(m["id"])
    return [sorted(groups[name]) for name in sorted(groups, key=lambda n: hashlib.sha256(n.encode()).digest())]


def run(arm, source, dbpath, budget):
    manifest = json.loads(source.read_bytes())
    groups = orders(manifest)
    ordered = [name for group in groups for name in group]
    if len(groups) != 20 or {len(g) for g in groups} != {9} or len(set(ordered)) != 180:
        raise ValueError("expected 20 complete work orders")
    count = Counter()
    timings = Counter()
    start = time.monotonic()

    def log(event, **extra):
        print(json.dumps(dict(event=event, cpu=cpu(), wall=time.monotonic() - start,
                              checker_cpu=timings["cpu"], checker_wall=timings["wall"], **extra)),
              flush=True)

    def instrument(fn):
        def measured(*args, **kwargs):
            wall, work = time.monotonic(), cpu()
            result = fn(*args, **kwargs)
            timings.update(cpu=cpu() - work, wall=time.monotonic() - wall)
            return result
        return measured

    # Identical pass boundary in both pinned implementations. Observe the
    # top-level per-model loop, excluding input validation and ledger hashing.
    original = campaign.fingerprint
    def mark(value):
        caller = sys._getframe(1)
        if (caller.f_code is campaign.execute.__code__ and isinstance(value, dict)
                and value.get("format") == "scout/1"):
            if count.total() == budget:
                log("preempt")
                os._exit(EXIT)
            name = caller.f_locals["name"]
            count[name] += 1
            if count[name] > 2:
                raise ValueError("unexpected third pass in one worker")
            log("pass", model=name, phase=count[name])
        return original(value)

    campaign.fingerprint = mark
    campaign.run = instrument(campaign.run)
    campaign.portable.run = instrument(campaign.portable.run)
    with project.connect(dbpath, create=not dbpath.exists()) as db:
        if not db.execute("SELECT 1 FROM versions").fetchone():
            project.register(db, source, ordered)
        saved = [m for (m,) in db.execute(
            "SELECT json_each.value FROM runs,json_each(payload,'$.audit.models') "
            "ORDER BY runs.id, CAST(json_each.key AS INTEGER)")]
        if saved != ordered[:len(saved)]:
            raise ValueError("invalid checkpoint order")
        plans = set()
        if arm == "batch" and db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='scout_batches'").fetchone():
            plans = {name for name, in db.execute("SELECT name FROM scout_batches")}
    log("start", saved=len(saved))
    committed = list(saved)

    def record(names):
        if names != ordered[len(committed):len(committed)+len(names)] or any(count[n] != 2 for n in names):
            raise ValueError("unmatched model passes or non-prefix work")
        committed.extend(names)
        log("commit", models=names)

    if arm == "batch":
        from scout import batch
        advance = batch._step

        def step(*args):
            outcome = advance(*args)
            if outcome is None:
                record([ordered[len(committed)]])
            return outcome
        batch._step = step

    for i, group in enumerate(groups):
        pending = [m for m in group if m not in committed]
        if not pending:
            continue
        if arm == "batch":
            name = f"order{i}"
            if name in plans:
                batch.resume(dbpath, name)
            else:
                batch.start(dbpath, name, models=group, backend="dual")
        else:
            for models in ([pending] if arm == "project" else [[m] for m in pending]):
                with project.connect(dbpath) as db:
                    project.run(db, models, reviews=[], backend="dual", seconds=90, product_limit=100000)
                record(models)
    if committed != ordered:
        raise ValueError("worker omitted models")
    log("complete")


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
