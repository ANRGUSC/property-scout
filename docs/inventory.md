# Review a model inventory before checking requirements

Start with a [campaign manifest](campaign.md) and explicitly select the models
to inspect. From a checkout with the CLI installed, run

```bash
property-scout discover examples/requirements/campaign.json \
  --model drain --model stalled -o inventory.json
```

The inventory validates approved evidence digests and the campaign's formula
bindings. It reads the selected graphs without running a checker, changing
the manifest or executing the modeled component. The manifest digest covers
the entire input manifest, including declarations of unselected models.
Unselected graphs are never opened.

## Four questions for review

| Dimension | What to record | Example |
|---|---|---|
| Machine | Which logical state machine does the model describe? | Queue worker |
| Representation | How was its state captured? | Python API snapshots |
| Configuration | Which scenario and environment apply? | Capacity two, drain on stop |
| Requirements | Which externally motivated claims are bound to observables? | Stop is followed by an empty queue |

Each entry in `models` can include the nonempty strings `machine`,
`representation` and `configuration`. Omitted labels default to the model
ID. The output marks those groups with `defaulted: true`. Repeated labels
are a way to organize review. They establish neither equivalence nor
coverage across implementations. Only explicitly selected combinations
are included.

## Reading the report

1. In `dimensions.requirements`, follow the reference for each statement.
   Check its formula against the intended behavior. Each model's
   `observables` links back to requirement IDs, distinguishing occurrences
   in formulas from trigger annotations and fairness assumptions.
2. Compare `hits` with `positions`. State positions are reachable graph
   rows. Step positions are real outgoing edges, including parallel edges
   and excluding implicit stutters. These counts say nothing about frequency
   on a particular execution.
3. Investigate `gaps`. Constant observations can indicate a deliberate
   invariant or a missing scenario. A goal warning covers a positive atom
   in recovery, `F goal` or `G(condition → F goal)`. It does not interpret
   arbitrary Boolean contexts. Trigger reachability alone cannot establish
   nonvacuity.
4. An unbound action has no true step predicate on some edges. For the
   supplied drain graph, `submit` is unbound but `stop` has an explicit
   event. The example row and slot identify a concrete edge. State facts
   can still describe its effects. An event without a property has a step
   binding but none of its true step predicates occurs in a formula.
5. The manifest does not declare expected negative controls. Check external
   review records for an intentional failing case. A second selected model
   or a suggestive model name cannot confirm a negative control.

## Deciding whether a candidate deserves a contract

Candidates are questions for human review. The inventory proposes
`G(event → X fact)` or its negative postcondition when every matching edge
has that outcome and at least one changes the fact. At least one of the
two observables must be absent from current formulas. For remaining
unused, nonconstant state facts it can ask whether the fact should be
recoverable from every state. No recovery guarantee is presumed.

The search considers up to 32 nonconstant state facts and 32 observed
events per model. It prioritizes observables absent from formulas, then
larger hit counts, breaking ties by name. It considers every matching edge
and emits at most one postcondition per event and eight questions per model.
The inventory and gap counts cover the full selected graphs.

Before adopting a question, identify an independent requirement source,
confirm the event and state semantics, specify assumptions and bounds,
and design a negative control. Only then give the claim a stable ID,
statement and reference in the manifest and run the campaign.
