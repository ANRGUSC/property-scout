# Resuming exploration across finite graphs

Start with a frozen [induction](induction.md) or [multi-configuration](generalize.md)
report. Pass only graphs you approve for checking. Scout reads JSON or gzip JSON
and runs the portable checker locally. It never executes commands from a graph
or searches directories for additional configurations.

From the checkout, try the queue example with fresh filenames.

```sh
python -m scout induce examples/requirements/drain.json -o frozen.json
python -m scout pursue frozen.json examples/requirements/stalled.json \
  --db history.sqlite --budget 1 -o first.json
python -m scout pursue frozen.json examples/requirements/stalled.json \
  --db history.sqlite --budget 1 -o second.json
```

The first report leaves one pair pending. The next invocation picks up that
pair. Append further target paths after the first graph to expand the search.
Use the same frozen file and database. Each report covers only the supplied
targets. Include earlier targets if their results should inform scheduling.
Omitting a graph preserves its history. Target IDs in `graphs` follow input
order. Results use these content fingerprints and zero-based candidate indices.
Omit `-o` for stdout. File output requires a new path.

## How the budget works

One attempt covers one hypothesis on one graph, including a check that finds
no trigger. Use `--budget 0` to inspect the matrix. Each attempt commits
separately, so after interruption only unfinished work needs repeating. Use
one writer and a dedicated trusted local SQLite database. The database stores
the frozen suggestions and attempt history, including traces. Keep the original
graphs for replay. Changing any part of the frozen report starts a separate
study. Changing graph content creates a new target. Duplicate targets and
reuse of training fingerprints are rejected. Distinct fingerprints alone
cannot establish independence. Check that observables mean the same thing
across graphs.

After each attempt Scout favors pairs with observable triggers, then unseen
triggers, then hypotheses violated on another target. It breaks ties by
fewest exercised attempts per hypothesis and per trigger, frozen rank,
most trigger slots, then graph fingerprint. Only the latest result per pair
counts. The order is deterministic given the same results and inputs.
The portable checker's wall-clock deadline may affect results.

## Reading the report

`attempts` lists this invocation's choices in order. `results` and `counts`
cover the full selected matrix. `remaining` counts eligible attempts under
the current node limit. A zero here can still leave unresolved questions.

| Verdict | Interpretation |
| --- | --- |
| Pending | The pair has no saved result. |
| Unexercised | No reachable trigger slot. A vacuous implication gives no supporting evidence. |
| Inconclusive | Checking stopped without a verdict. Inspect the reason and increase `--limit` above the last attempted cap to retry. The default is 100000. |
| Violated | A counterexample was replayed against the graph. Scout repeats replay on resume. |
| Verified | The implication holds on this finite graph with at least one trigger slot. |

The scheduler preserves frozen hypotheses and ignores any prior transfer
labels in the input when deciding what to check. Results carry no fairness
assumptions. Even universal agreement across the selected graphs requires
human review before adopting a requirement. See [portable limits](portable.md).

The equivalent Python entry point is
`scout.pursuit.pursue(frozen, graphs, db, budget, limit=100000)`. Supply a
decoded suggestions report, an iterable of decoded scout/1 graphs and a
SQLite path. It returns the report as a dictionary.
