# Planning the next verification run

`scout.planner.summarize(manifest, history)` assesses a current campaign.
`scout.planner.prioritize(manifest, history, budget)` recommends whole models
for a subsequent run. Both functions work on already loaded local data.
They neither run a checker nor approve evidence.

## What counts

A manifest declares models and requirements. A model can carry three
optional nonempty string labels, such as `machine="queue"`,
`representation="executable"` and `configuration="capacity-two"`. The fourth
dimension is the requirement ID. Counts cover exactly the declared models
times the declared requirements. Two models with the same labels remain
distinct. A null label groups models without a supplied value. The planner
does not invent unlisted configurations or infer that the inventory is complete.

History is a chronological list of records with increasing integer `run_id`,
a `ledger` in scout-campaign-result/1 format and a `gates` list indexed by
model and requirement. Use trusted, validated records. This planner neither
authenticates historical data nor reads the current evidence files. Running
the campaign still requires validation of the approved inputs.

For each pair the latest observation is either current or stale. Pairs with
no observation are missing. Changing the component, model labels, bounds,
producer revision, evidence digest or requirement digest makes an observation
stale. Even an edited requirement statement counts. A missing historical
label can be inherited from an identical manifest. No earlier passing result
silently replaces a more recent stale one.

Changing unrelated fields can preserve individual raw verdicts while
invalidating manifest-wide reviews. Such rows request a renewed review.
Only explicit passes on all eight gates contribute to `all_gates_pass`.
The cell's `status` and counts `verified`, `violated` and `inconclusive`
preserve raw verdicts. Inspect `gated_status`, `gated_verified`,
`gated_violated` and `gated_inconclusive` for outcomes after evidence review.
Missing or outdated reviews make gated verdicts inconclusive. Even a
reproduced violation may pass evidence gates. Check `needs_attention`
separately. Opposite conclusive verdicts on the same inputs block promotion
until the conflict is resolved. For example, a newly verified observation
cannot clear a violation on the identical model and requirement. The latest
raw verdict remains visible alongside the conflict.

Each project run records a first attempt and a repeat. The planner matches
their cells by model and requirement ID. It accepts different valid traces
for the same verdict. Inspect `repeat_status` and `repeat_only_violations`
for counterexamples seen only in the second attempt. Retrieve them from
the exported run's `repeat.cells`. The first-attempt counts stay separate.
A plan that becomes stale because the project expanded during selection or
execution cannot append evidence to the new revision.

The checker revision and resource limits
are properties of past runs. To compare them directly use the campaign diff.

## Spending a budget

The budget is a positive integer measured in models, each checked against
all requirements. Selection is greedy and deterministic. Compare candidates
in this order, breaking ties at each step.

1. More missing or stale pairs.
2. More labeled values absent from current evidence and earlier selections.
3. More labeled values distinct from this batch's earlier selections.
4. More pairs lacking a control, exposure or sensitivity evidence.
5. More pending pairs, then the oldest last run, then lexical model ID.

For example, if two models use the same queue snapshot and a third uses a
different representation, a budget of two initially favors one queue model
and the alternative. An added requirement creates fresh work for all three.

A second run with the same unresolved verdict, review reasons and gate
outcomes on this manifest pauses automatic selection for that pair. A paused
pair may still execute alongside another requirement on its model. The
assessment retains corrective actions in `next_experiments`. For instance,
an unreachable trigger calls for a changed workload. Rerunning the same
graph cannot create exposure. Review these actions **before** executing
a recommendation. A model with no pending work is omitted. An empty
`selected` list can therefore indicate either clean results or a need for
intervention. Check the assessment in either case.
