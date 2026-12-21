"""Three small, deterministic local APIs and their explicit graph bindings."""

from collections import deque
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Callable


CLAIM = "settled-reachable"
SECONDS = 30
PRODUCT_LIMIT = 100_000
VARIANTS = ("reference", "changed", "idle-only")


def scheduler_transition(state, action, variant):
    if variant == "idle-only" and action == "enqueue":
        return None
    if state == "running" and action == "finish" and variant == "changed":
        return "held"
    return {
        ("idle", "inspect"): "idle",
        ("idle", "enqueue"): "queued",
        ("queued", "launch"): "running",
        ("running", "finish"): "idle",
    }.get((state, action))


def queue_transition(state, action, variant):
    if variant == "idle-only" and action == "enqueue":
        return None
    if state == "paused-two" and action == "resume" and variant == "changed":
        return "stranded"
    return {
        ("empty", "inspect"): "empty",
        ("empty", "enqueue"): "one",
        ("one", "enqueue"): "two",
        ("one", "take"): "empty",
        ("one", "pause"): "paused-one",
        ("two", "take"): "one",
        ("two", "pause"): "paused-two",
        ("paused-one", "resume"): "one",
        ("paused-two", "resume"): "two",
    }.get((state, action))


def document_transition(state, action, variant):
    if variant == "idle-only" and action == "edit":
        return None
    if state == "pending" and action == "sync" and variant == "changed":
        return "local-only"
    return {
        ("synced", "inspect"): "synced",
        ("synced", "edit"): "editing",
        ("editing", "revert"): "synced",
        ("editing", "save"): "pending",
        ("pending", "sync"): "synced",
        ("local-only", "edit"): "local-draft",
        ("local-draft", "save"): "local-only",
    }.get((state, action))


@dataclass(frozen=True)
class API:
    name: str
    initial: str
    states: tuple
    actions: tuple
    transition: Callable[[str, str, str], str | None]

    def successors(self, state, variant):
        for action in self.actions:
            target = self.transition(state, action, variant)
            if target is not None:
                yield action, target


APIS = (
    API("scheduler", "idle", ("idle", "queued", "running", "held"),
        ("inspect", "enqueue", "launch", "finish"), scheduler_transition),
    API("queue", "empty", ("empty", "one", "two", "paused-one", "paused-two", "stranded"),
        ("inspect", "enqueue", "take", "pause", "resume"), queue_transition),
    API("document", "synced", ("synced", "editing", "pending", "local-only", "local-draft"),
        ("inspect", "edit", "revert", "save", "sync"), document_transition),
)

MODELS = {f"{api.name}-{variant}": (api, variant) for api in APIS for variant in VARIANTS}


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load(path):
    return json.loads(path.read_bytes())


def graph(api, variant):
    states = {api.initial: 0}
    pending = deque([api.initial])
    rows = []
    while pending:
        state = pending.popleft()
        actions = []
        for action, target in api.successors(state, variant):
            if target not in states:
                states[target] = len(states)
                pending.append(target)
            actions.append(dict(name=action, to=states[target], truth=[]))
        truth = ["settled"] if state == api.initial else ["unsettled"]
        rows.append(dict(actions=actions, truth=truth))
    return dict(format="scout/1", initial=[0], mode="Terminal",
                atoms=dict(settled="state", unsettled="state"), rows=rows)


def prepare(root):
    root.mkdir()
    models = []
    for name, (api, variant) in MODELS.items():
        packet = graph(api, variant)
        filename = name + ".json"
        save(root / filename, packet)
        models.append(dict(id=name, path=filename, sha256=fingerprint(packet), revision="fixtures/1",
                           bounds="states: " + ", ".join(api.states) + "; actions: " + ", ".join(api.actions)))
        check = dict(id=CLAIM, model=name, kind="recover", formula="settled")
        save(root / (name + "-checks.json"), dict(schema="scout-project-checks/1", checks=[check]))
    save(root / "manifest.json", dict(schema="scout-campaign/1", component="Local recovery exercises",
         models=models, requirements=[dict(id=CLAIM, kind="recover", formula="settled",
         trigger="unsettled", reference="evaluation/v22/PROTOCOL.md#frozen-fixture-matrix",
         statement="Every reachable state admits a return to the settled state.")]))
