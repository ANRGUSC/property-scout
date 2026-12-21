"""Write replayable fidelity receipts for both OrderedDict policies and a control."""

import argparse
import json
from pathlib import Path

from scout.explore import explore
from scout.fidelity import measure, verify

from .build import CAPACITY, KEYS, Experiment, build


def _observe(exp):
    # Read the live object directly rather than evaluating the graph predicates.
    data = exp.cache.data
    states = []
    if not data:
        states.append("empty")
    if len(data) <= CAPACITY:
        states.append("bounded")
    if exp.ages.keys() == data.keys():
        states.append("members_match")
    key = dict(order=list(data.keys()), ages=dict(exp.ages))
    return key, states, ["clear", *("read:" + key for key in KEYS)]


def _transition(exp, label):
    event = exp.step(label)
    if label == "clear":
        return event, ["clear"]
    facts = []
    if event["hit"]:
        facts.append("hit")
    if event["expected"] is not None:
        facts.append("evict")
    if event["expected"] == event["victim"]:
        facts.append("correct_victim")
    return event, facts


def cache(refresh=True, depth=5):
    return measure(build(refresh), lambda: Experiment(refresh), _observe, _transition, depth=depth)


def incomplete():
    # The first two events agree. The third depends on an omitted counter.
    def tick(history, label):
        history.append(label)
        return len(history) == 3

    model = explore(list, lambda _: ["tick"], tick, lambda _: 0,
                    states={"ready": lambda _: True}, steps={})
    return measure(model, list, lambda _: (0, ["ready"], ["tick"]),
                   lambda history, label: (tick(history, label), []), depth=3)


def write(destination):
    destination.mkdir(parents=True, exist_ok=False)
    for name, receipt in (("lru", cache()), ("fifo", cache(False)), ("incomplete", incomplete())):
        (destination / f"{name}.json").write_text(
            json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8")
        summary = verify(receipt)
        print(name, summary["status"], summary["prefixes"], "prefixes", summary["mismatch"] or "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="fresh directory")
    write(parser.parse_args().destination)
