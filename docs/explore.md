# From mutable Python APIs to a campaign graph

Use `scout.explore.explore` for a deterministic object that can be created
afresh and driven through a small finite vocabulary. For a pure immutable
model, `scout.adapters.graph` remains the simpler choice.

This example bounds a stack by enabling pushes only below depth two. It
makes no claim about what happens when a client attempts a third push.

```python
import json
from pathlib import Path
from scout.adapters import fingerprint
from scout.explore import explore

def enabled(s):
    return (["push:A", "push:B"] if len(s) < 2 else []) + (["pop"] if s else [])

def call(stack, action):
    if action == "pop":
        return stack.pop()
    stack.append(action[-1])

result = explore(
    list, enabled, call, list,
    states={"empty": lambda s: not s},
    steps={"popped_A": lambda before, action, event, after:
           action == "pop" and event == "A"},
)
assert len(result.graph["rows"]) == 7
Path("stack.json").write_text(json.dumps(result.graph), encoding="utf-8")
print(fingerprint(result.graph))
```

Use the printed digest with the graph's path, bounds and producer revision in
a [campaign](campaign.md). See the [cache walkthrough](../examples/lru_cache/README.md)
for a complete producer, five requirements and a deliberate policy mismatch.

## What to supply

- `factory()` must return a fresh object in the same initial state.
- `snapshot(object)` must include all state affecting future results, including
  any harness or reference data. Encode order-sensitive data as lists.
- `actions(snapshot)` returns distinct nonempty string labels for **all**
  permitted choices. Empty means terminal. The explorer sorts these labels.
  Make an attempted but rejected operation an explicit action if its behavior
  matters. Otherwise the checker cannot reason about that attempt.
- `step(object, label)` executes one action and returns an event, possibly
  `None`. Encode expected exceptions as explicit observations. An exception
  escaping any callback stops the build.
- `states` and `steps` map distinct atom names to boolean predicates.
  State predicates receive a snapshot. Step predicates receive the earlier
  snapshot, label, event and resulting snapshot. Each observer sees a fresh
  copy. Use pure callbacks.
- Snapshots and events use lists, string-keyed dictionaries, strings, integers,
  booleans or `None`. Dictionary key order is ignored. Floats, tuples, custom
  classes and implicit string conversion are excluded. The complete canonical
  snapshot string is the equality key, so integer 1 and boolean true differ.

## How to interpret the evidence

Breadth-first exploration assigns one shortest action path to each snapshot.
Each outgoing action starts on a newly constructed object. Prefix replay
checks both snapshots and returned events. A second expansion checks the
entire row, including the enabled labels and atom valuations. For every
alternate incoming edge from a canonical history, the explorer also compares
the next row. This can expose missing state when the omission affects the
next call. A hidden counter that changes behavior only several calls later
can evade this check. Inspect the key and the workload independently.

The result includes `graph` in scout/1 format, `snapshots` and `paths`
indexed by state ID, and `calls`, the count of actual step invocations,
including replay. Handle local snapshots as application data. The exported
graph itself includes action names and atom valuations.

Defaults are `mode="Terminal"`, `max_states=10000`, `max_edges=100000`
and `max_calls=1000000`. A cap aborts exploration if another state, explicit
edge or call is needed. No partial graph is returned. Replay cost grows with
path length and branching factor. The limits cannot interrupt a blocking
callback or constrain an individual snapshot's memory use. Run only trusted
code with isolated state, free of external side effects.
