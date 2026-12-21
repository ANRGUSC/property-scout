# Is a state key faithful to the API?

Two different histories may have the same snapshot today and produce
different results several calls later. A graph built by keeping one shortest
history per snapshot would lose that difference. Use a separate, bounded
walk of the actual API to check whether merging those histories preserves
observations. Choose the action vocabulary, observations and depth before
reading the results.

## Run the OrderedDict example

From the repository root, choose a fresh output directory.

```sh
python -m examples.lru_cache.fidelity cache-check
python -m scout fidelity cache-check/lru.json
python -m scout fidelity cache-check/fifo.json
python -m scout fidelity cache-check/incomplete.json
```

The last command intentionally exits 1. A counter is missing from the key.
The first and second calls to `tick` return false. On the third call it
returns true. The single-state graph still has the same labels and enabled
actions. The full-history check distinguishes these two paths via the event
payload alone.

| Input | Depth | Prefixes | States visited | Edges visited | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| LRU | 5 | 1,365 | 10/10 | 40/40 | pass |
| FIFO | 5 | 1,365 | 22/22 | 88/88 | pass |
| Omitted counter | 3 | 4 | 1/1 | 1/1 | fail |

Each cache run performs 12,744 calls during measurement. Four actions are
enabled at each prefix, including the empty prefix. Each prefix is replayed
twice from scratch. At depth four the FIFO run reaches every state but
misses outgoing edges, so it returns `unknown`.

Fidelity and requirements answer different questions. The FIFO graph
accurately records a policy that violates the LRU contract. Run the
[cache campaign](../examples/lru_cache/README.md) to see the policy failure.
The event and snapshot logic in
[the example](../examples/lru_cache/fidelity.py) reads the live experiment
and recomputes atom names separately from the graph predicates. The
experiment and its reference ages are shared, so a mistake in both producers
can still escape detection.

## Add an API

Start with an [Exploration](explore.md). Keep the audit observer independent
of its snapshot and predicate callbacks. For example, the following code
checks a list with a one-item capacity.

```python
import json
from pathlib import Path
from scout.explore import explore
from scout.fidelity import measure, verify

def execute(items, label):
    if label == "take":
        return items.pop()
    items.append("x")

model = explore(
    list, lambda s: ["take"] if s else ["put"], execute, list,
    states={"full": lambda s: len(s) == 1},
    steps={"returned": lambda s, a, e, t: e is not None},
)

def observe(items):
    if len(items) == 0:
        return [], [], ["put"]
    return [*items], ["full"], ["take"]

def transition(items, label):
    event = execute(items, label)
    return event, ["returned"] if label == "take" else []

receipt = measure(model, list, observe, transition, depth=8)
assert verify(receipt)["status"] == "pass"
Path("list.json").write_text(json.dumps(receipt), encoding="utf-8")
```

- `factory()` must produce an isolated fresh instance. Use only trusted,
  deterministic callbacks without external side effects.
- `observe(instance)` returns the candidate state key, true state atom
  names and all enabled action labels. Read the actual object. Include any
  data conditioning future outcomes. Keep observers pure.
- `transition(instance, label)` performs one real action and returns the
  raw event and true step atom names. Capture the before-state here if needed.
- Use exact JSON keys and events as in `explore`. Strings, integers,
  booleans, null, lists and string-keyed objects are supported. Label
  collections must have distinct nonempty names.
- `depth` is required and counts real actions, from 1 through 128.
  `max_prefixes` and `max_calls` default to their ceilings of 100,000 and
  1,000,000. Each collection of names is limited to 100,000 entries.
  Canonically encoded receipts are limited to 64 MiB.
  Exceeding a cap or seeing unstable replays aborts measurement. No partial
  result can pass. Choose small bounds first. Replay grows exponentially
  with branching. The caps cannot stop an individual callback or limit the
  size of one event.

## What the receipt establishes

Measurement enumerates every enabled history through the bound in
breadth-first order, with labels sorted lexically. The live API determines
the next actions. No state key prunes this traversal. Every replay checks
all shared ancestors against earlier observations. Terminal states stop
the walk, including under `Tlc` semantics where the checker may add
synthetic steps for property evaluation.

A `scout-fidelity/1` receipt contains the graph, a unique snapshot per state,
depth, call count and a flat list of observations. Each row contains a path,
key, true state atoms, enabled actions, incoming raw event and true step
atoms. At the root the event is null and the step valuation is empty.
The SHA-256 checksum covers all other fields in canonical JSON.

Offline verification checks the complete tree shape and counts. It then
walks the graph along each path and compares the reached key, state facts,
enabled actions and incoming step facts, including at the depth boundary.
The graph stores no raw event payloads. For each source state and action
the first recorded event is the reference for every later occurrence.
Only actions actually taken can contribute event evidence.

- **Pass** requires agreement throughout the bounded tree and visits to
  every graph state and explicit edge.
- **Unknown** indicates agreement with incomplete graph coverage. Increase
  depth or reconsider the workload.
- **Fail** identifies the shortest distinguishing path, breaking ties
  lexically. The report gives the field, expected and actual values,
  graph state and any earlier reference path to that state or edge. Coverage counts
  stop at the first disagreement.

Use `--graph-sha256` with the campaign's approved canonical graph fingerprint
to bind the audit to the model. Use `-o summary.json` to save the result.
The command accepts local JSON receipts up to 64 MiB and never imports
application code from the receipt. Exit codes are 0 for pass, 1 for fail
or unknown and 2 for invalid input.

Offline verification checks consistency of recorded observations. It cannot
authenticate their origin, recover omitted actions if both observers missed
them, or establish behavior beyond the bound. Preserve the producer code,
revision and workload and rerun the producer to reproduce evidence. Review
snapshots and events for private data before sharing receipts.
