# Inferring event guards and effects

`scout.induction.suggest(graph, limit=10)` reads one validated `scout/1` graph
and returns a ranked list of hypotheses. No profile, second model, fairness
assumption or requirement is needed. For example, if every push starts with
an open latch and ends with a closed latch, the list can include both
`G(push → ¬latched)` and `G(push → X latched)`.

Each item contains a Scout tuple `formula`, the step observable `trigger`,
the state `atom`, its Boolean `value`, and the `phase` (`pre` or `next`).
The evidence counts are structural.

| Field | Meaning |
| --- | --- |
| support | Explicit action slots carrying the trigger |
| sources | Distinct source rows with such slots |
| changes | Trigger slots where the atom changes value |
| contrast_states | Rows where the atom has the opposite value |

Parallel slots count separately. Repeated labels on a slot count once.
Neither implicit terminal loops nor TLC stuttering carry step observables.
An action name alone never activates a trigger.

The search retains up to 64 nonconstant state atoms by descending size of
the smaller truth class and up to 64 observed step atoms by descending
support. Ties use ascending atom names. It checks all real edges for each
selected trigger. A guard requires unanimity at the source. An effect
requires unanimity at the destination and at least one change, so a fact
held unchanged across the trigger yields only a guard. Both polarities are
eligible. Distinct names can encode correlated observations.

Each round takes the best remaining item for each trigger, ranking within
a round by descending changes, sources, contrast states and support,
then preferring effects and ascending trigger and atom names. The result
is truncated to the nonnegative integer limit. At most 8,192 formulas are
considered after vocabulary selection. The limit controls output size
and does not sample rows or shorten graph validation.

These counts are neither probabilities nor evidence of intent. A single
edge can support a hypothesis, and duplicating slots can influence rank.
Check each candidate against an independent requirement and other
configurations before adoption. For a separate model with the same atoms,
one can replay proposals without fairness assumptions as follows.

```python
from scout.induction import suggest
from scout.portable import run

jobs = [(item["formula"], ()) for item in suggest(reference_graph)]
answers = run(other_graph, jobs)
```

Replay on the input graph checks consistency with the observed transitions.
It cannot establish that the proposed behavior is required or generalizes.

## Try the command

From the checkout with Python 3.11 or newer, run

```sh
python -m scout induce examples/requirements/drain.json \
  --against examples/requirements/stalled.json --top 10 -o review.json
```

Choose a fresh output path. Both inputs are explicit graphs. The optional
second graph must declare the same atoms with the same kinds. It never
influences ranking. Each transfer records support and a portable checker
verdict, including a replay for violations. An absent trigger is marked
`Unexercised`. The hashes identify the inputs, but do not establish that
the graphs were independently collected. Keep both originals for review.
