"""Regenerate graph evidence from two simple executable bounded queue models."""
import json
from pathlib import Path
from scout.adapters import graph, fingerprint

HERE = Path(__file__).resolve().parent


def transitions(state, stalled):
    count, stopped = state
    if stopped:
        if count:
            # Both models share the same declared actions; the alternative
            # models a worker that erroneously discards its drain signal.
            yield "serve", (count if stalled else count - 1, True)
        else:
            yield "idle", state
    else:
        if count < 2:
            yield "submit", (count + 1, False)
        if count:
            yield "serve", (count - 1, False)
        yield "stop", (count, True)


def create(stalled):
    return graph(
        [(0, False)], lambda state: transitions(state, stalled),
        {"empty": lambda s: s[0] == 0, "stopped": lambda s: s[1]},
        {"stop": lambda _, action, __: action == "stop"},
    )


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def main():
    variants = []
    for key, stalled in [("drain", False), ("stalled", True)]:
        g = create(stalled)
        save(f"{key}.json", g)
        variants.append(dict(id=key, path=f"{key}.json", sha256=fingerprint(g),
                             revision="queue-demo/1:" + key,
                             bounds="capacity 2; submit/serve/stop/idle; one worker"))
    save("campaign.json", {
        "schema": "scout-campaign/1", "component": "bounded queue example",
        "models": variants,
        "requirements": [
            {"id": "drains-after-stop", "reference": "README.md#queue-contract",
             "statement": "Every stop is followed by an empty queue.",
             "formula": ["always", ["implies", "stop", ["eventually", "empty"]]],
             "trigger": "stop"},
            {"id": "never-reopens", "reference": "README.md#queue-contract",
             "statement": "Once stopped, the queue never reopens.",
             "formula": ["always", ["implies", "stopped", ["always", "stopped"]]],
             "trigger": "stopped"},
        ],
    })


if __name__ == "__main__":
    main()
