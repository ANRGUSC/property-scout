# Discovering properties across configurations

A successful put can fill a queue of capacity one. A second capture at
capacity two lets Scout discard that effect as soon as one successful put
leaves room. Choose training configurations where the same observables have
the same meaning. Reserve a further configuration for testing transfer.

Run from the checkout with a fresh output path.

```sh
python -m scout induce examples/requirements/drain.json \
  --train examples/requirements/stalled.json -o shared.json
```

Repeat `--train` to add configurations. Use `--responses` to search for
delayed progress instead of guards and effects. The examples share a stop
effect, but the stalled queue can postpone emptying forever. Expect an
empty response list for this pair. Optional `--against` checks a separate
graph with the first input's vocabulary after ranking. The CLI refuses
duplicate training fingerprints and reuse of a training fingerprint for
transfer. Different fingerprints cannot establish independence.

## Python API

```python
from scout.generalize import responses, suggest

training = [small, large]  # decoded scout/1 graphs
local = suggest(training, limit=10)
progress = responses(training, limit=10)
```

Both functions accept an iterable of at least two graphs. The caller controls
duplicates. All graphs undergo validation even at limit zero. A limit must be
a nonnegative integer. For a single graph use [induction](induction.md).

Search considers every shared step observable exercised in each graph and
every shared state atom with both truth values in each graph. Names must
have the same kind throughout. Action names alone do not activate events.
For each polarity of a state literal L and event e, the following conditions
must hold separately in **every** graph.

| Phase | Formula | Evidence required |
| --- | --- | --- |
| pre | G(e → L) | Every e slot starts in L |
| next | G(e → X L) | Every e slot ends in L and at least one starts outside L |
| response | G(e → X F L) | Every path from every e destination reaches L, and some e destination is outside L |

A response starts at the destination. A true source alone cannot satisfy
it. Starting with rows satisfying L, Scout repeatedly adds rows with
successors all in the set. An outside terminal sink or cycle allows
indefinite delay. TLC stuttering permits indefinite delay from any outside
row, so training with a Tlc graph yields no delayed responses. No fairness
is assumed. An inevitable response may also occur without the trigger.

Each item has a tuple `formula`, `trigger`, `phase`, `atom`, Boolean `value` and
[structural evidence counts](induction.md) summed over inputs. The
`per_graph` list shows the same counts in input order. For responses,
`delayed` counts trigger slots ending outside L. Parallel slots count
separately, repeated labels on a slot count once.

## How ranking works

Let S be the number of distinct trigger sources in a graph. Each score
uses S + 1 in the denominator to discount sparse observations.

* For a guard the numerator is S times the fraction of rows with outgoing
  actions where the guard is false. A guard true at every actionable row
  scores zero and can appear at the end of a long list.
* For an effect it is the number of trigger sources outside L.
* For a response it is the number of sources with a delayed trigger slot.

The smallest score across graphs sets the base rank. Ties prefer effects
over guards, then larger minimum and total source counts, then ascending
trigger, atom and Boolean value. In that order, count earlier candidates
sharing the trigger, earlier ones sharing phase and literal, and twice
those sharing the trigger and atom. Divide the base score by one plus the
sum of these counts. Sort by descending adjusted score with base rank as
the tiebreaker, then take the requested prefix. This favors variety without
giving repeated parallel actions extra weight.

For A common facts and E common exercised events there are at most 2AE
local candidates or 2AE responses. For each fact the search scans rows
and labeled transitions. Response search also traverses predecessor lists
once per polarity. Ranking retains candidates and per-graph counts in
memory, so large vocabularies can be expensive even at a low output limit.

These are structural hypotheses. Correlated observables and common driver
restrictions can survive every training graph. Review against independent
requirements and inspect failures on unseen configurations before adoption.
