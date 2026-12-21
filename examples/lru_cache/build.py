"""Exercise two OrderedDict eviction policies against one independent LRU oracle."""

import argparse
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import platform

from scout.adapters import fingerprint
from scout.explore import explore

CAPACITY = 2
KEYS = ("A", "B", "C")


class Cache:
    def __init__(self, refresh):
        self.refresh = refresh
        self.data = OrderedDict()

    def access(self, key):
        hit = key in self.data
        victim = None
        if hit:
            if self.refresh:
                self.data.move_to_end(key)
        else:
            if len(self.data) == CAPACITY:
                victim, _ = self.data.popitem(last=False)
            self.data[key] = key
        return hit, victim


class Experiment:
    def __init__(self, refresh):
        self.cache = Cache(refresh)
        # The contract uses distinct-reference ages, independent of cache order.
        self.ages = {}

    def snapshot(self):
        return {"order": list(self.cache.data), "ages": self.ages}

    def step(self, action):
        if action == "clear":
            self.cache.data.clear()
            self.ages.clear()
            return None
        key = action.removeprefix("read:")
        hit, victim = self.cache.access(key)
        # A read increments the ages of keys more recent than the one
        # accessed. On a miss, every resident becomes one rank older.
        rank = self.ages.get(key, CAPACITY)
        expected = None
        for other in list(self.ages):
            if self.ages[other] < rank:
                self.ages[other] += 1
            if self.ages[other] == CAPACITY:
                expected = other
                del self.ages[other]
        self.ages[key] = 0
        return dict(hit=hit, victim=victim, expected=expected)


def build(refresh):
    return explore(
        lambda: Experiment(refresh),
        lambda state: ["clear", *(f"read:{k}" for k in KEYS)],
        Experiment.step,
        Experiment.snapshot,
        states={
            "bounded": lambda s: len(s["order"]) <= CAPACITY,
            "empty": lambda s: not s["order"],
            "members_match": lambda s: set(s["order"]) == s["ages"].keys(),
        },
        steps={
            "clear": lambda s, a, e, t: a == "clear",
            "evict": lambda s, a, e, t: a != "clear" and e["expected"] is not None,
            "correct_victim": lambda s, a, e, t: a != "clear" and e["victim"] == e["expected"],
            "hit": lambda s, a, e, t: a != "clear" and e["hit"],
        },
        max_states=100,
        max_edges=400,
    )


def requirement(name, statement, formula, **options):
    return dict(id=name, statement=statement, formula=formula,
                reference="README.md#cache-contract", **options)


REQUIREMENTS = [
    requirement("capacity", "At most two keys are resident.",
                ["always", "bounded"]),
    requirement("eviction", "Each required eviction removes the least recently read key.",
                ["always", ["implies", "evict", "correct_victim"]], trigger="evict"),
    requirement("membership", "The cache holds the last two distinct keys read since clear, or all if fewer.",
                ["always", "members_match"], trigger="hit"),
    requirement("clear", "Clearing the cache immediately leaves it empty.",
                ["always", ["implies", "clear", ["next", "empty"]]], trigger="clear"),
    requirement("recover", "The cache can reach empty from every reachable state.",
                "empty", kind="recover"),
]


def write(destination):
    packets = {name: build(refresh) for name, refresh in (("lru", True), ("fifo", False))}
    destination.mkdir(parents=True, exist_ok=False)

    def save(name, obj):
        (destination / name).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8")

    (destination / "README.md").write_bytes(Path(__file__).with_name("README.md").read_bytes())
    models = []
    revision = (f"{platform.python_implementation()} {platform.python_version()} "
                f"build.py sha256={hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}")
    for name, result in packets.items():
        filename = f"{name}.json"
        save(filename, result.graph)
        save(f"{name}-states.json", dict(paths=result.paths, snapshots=result.snapshots,
                                         calls=result.calls))
        models.append(dict(id=name, path=filename, sha256=fingerprint(result.graph),
                           bounds="capacity 2, serial reads of A/B/C and clear",
                           revision=f"{revision} {name}"))
    save("campaign.json", dict(schema="scout-campaign/1", component="OrderedDict cache",
                               models=models, requirements=REQUIREMENTS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="fresh directory for reviewable evidence")
    write(parser.parse_args().destination)
