"""Task-specific manual reference implementation with per-model checkpoints."""

from collections import deque
import os

from .fixtures import CLAIM, MODELS, fingerprint, load, save


def shortest_routes(api, variant, initial):
    pending = deque([initial])
    paths = {initial: []}
    while pending:
        state = pending.popleft()
        for action, target in api.successors(state, variant):
            if target not in paths:
                paths[target] = paths[state] + [action]
                pending.append(target)
    return paths


def check(name, api, variant):
    paths = shortest_routes(api, variant, api.initial)
    traps = [state for state in paths if api.initial not in shortest_routes(api, variant, state)]
    witness = None if not traps else paths[traps[0]]
    trigger_hits = len(paths) - 1
    status = ("failure" if traps else "pass") if trigger_hits else "unexercised"
    return dict(model=name, claim=CLAIM, status=status, complete=True, state_count=len(paths),
                trigger_hits=trigger_hits, witness=witness, paths=paths)


def replay(api, variant, path):
    state = api.initial
    for action in path:
        state = api.transition(state, action, variant)
        if state is None:
            raise ValueError("manual witness uses a disabled action")
    if api.initial in shortest_routes(api, variant, state):
        raise ValueError("manual witness reaches a recoverable state")


def run(output, fixture_root):
    for name, (api, variant) in MODELS.items():
        checkpoint = output / (name + ".json")
        source_sha256 = fingerprint(load(fixture_root / (name + ".json")))
        if checkpoint.exists():
            retained = load(checkpoint)
            if retained["source_sha256"] != source_sha256:
                raise ValueError("checkpoint is for a different model")
            continue
        result = check(name, api, variant)
        result["source_sha256"] = source_sha256
        durable = checkpoint.with_suffix(".tmp")
        save(durable, result)
        os.replace(durable, checkpoint)


def review(output, fixture_root):
    decisions, replays = [], 0
    for name, (api, variant) in MODELS.items():
        result = check(name, api, variant)
        result["source_sha256"] = fingerprint(load(fixture_root / (name + ".json")))
        retained = load(output / (name + ".json"))
        if result != retained:
            raise ValueError("retained manual result disagrees with fresh evaluation")
        if retained["witness"] is not None:
            replay(api, variant, retained["witness"])
            replays += 1
        decisions.append(retained)
    return dict(decisions=decisions, model_checkpoints=len(decisions),
                programmed_model_rereads=len(decisions), control_witness_replays=replays)
