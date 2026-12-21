# Reading a campaign counterexample

A violation needs an execution that contradicts the selected requirement.
The replay code reads the approved graph and the raw trace. It checks the
initial state, outgoing action slot, action label and destination on every
transition. It reconstructs the observations from the graph. A disagreement
raises `ValueError`.

## A queue that never drains

Run this from the checkout with Python 3.11 or later. The snippet replays
one possible counterexample to `drains-after-stop` in the
[queue campaign](../examples/requirements/campaign.json).

```python
import json
from pathlib import Path
from scout.campaign import validate_graph_packet
from scout.witness import explain

source = Path("examples/requirements/stalled.json")
graph = validate_graph_packet(json.loads(source.read_bytes()))
job = (("always", ("implies", "stop", ("eventually", "empty"))), ())
result = {
    "verdict": "Violated",
    "trace": {
        "start": 0,
        "prefix": [
            {"slot": 0, "action": "submit", "to": 1},
            {"slot": 2, "action": "stop", "to": 4}
        ],
        "cycle": [{"slot": 0, "action": "serve", "to": 4}]
    }
}
path = explain(graph, job, result)
for step in path["prefix"] + path["cycle"]:
    print(step["action"], step["formula_holds"], step["obligation_holds"])
```

| Action | Formula holds on this suffix | Obligation holds here |
| --- | --- | --- |
| submit | False | True |
| stop | False | False |
| serve | True | True |

The prefix runs once and the cycle repeats forever. At `stop`, the queue is
nonempty. Repeating `serve` leaves it in state 4 forever. The entire formula is
already false at `submit` because its future contains the failed obligation.
Starting at `serve`, the formula holds because there are no further stop events.
This last value says nothing about the outstanding obligation from `stop`.

## Replay semantics

- Each position pairs the source state's `state_truth` with the chosen outgoing
  transition's `step_truth`. The synthetic stutter has slot −1, an empty action
  name and no step facts. It is allowed at dead ends in Terminal mode and at
  any state in Tlc mode.
- LTL requires a nonempty cycle returning to its entry. A weakly fair step
  enabled at every cycle state must occur on the cycle. Strong fairness needs
  an occurrence if enabled at any cycle state. The `fairness` summary includes
  availability and actual occurrence for each declared step.
- `formula_holds` evaluates the entire formula on the infinite execution from
  each position. For an outer `always`, `obligation_holds` evaluates its operand
  there. The interpreter computes temporal operators by backward passes over
  the loop and prefix. For until, a cycle with the left side always true and
  the right side always false is accepted only by weak until.
- `kind="recover"` requires a finite prefix with an empty cycle. Replay explores
  every state reachable from the endpoint, including the endpoint itself. Any
  path to the goal invalidates the witness. `trap_reachable_states` counts this
  endpoint's reachable region. The campaign's `trap_states` counts all states in
  the graph without a path to the goal. Per-step LTL truth is inapplicable.
- The Python API takes a validated graph and the campaign's compiled
  `(formula, fairness)` pair. Replay checks one violating witness. The model
  bounds, observation bindings and fidelity to the implementation still need
  review. It cannot certify a positive verdict.
