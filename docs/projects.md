# Persistent verification campaigns

Property Scout keeps a local SQLite database of approved model snapshots, requirements,
runs, audits and gate decisions. Each run checks a whole model against every
requirement. The planner uses prior results to rank the next batch. A project covers
**one component**. You can group its models by machine, representation and
configuration. Each stable requirement ID forms the fourth dimension.

## Try two iterations

Use Python 3.11+ in a checkout. No compiler or network is needed for this example.
Choose a new database filename.

```sh
python -m scout discover examples/requirements/campaign.json --model drain --model stalled -o inventory.json
python -m scout init queue.db examples/requirements/campaign.json --model drain --model stalled
python -m scout plan queue.db --budget 1
python -m scout run queue.db --budget 1
python -m scout coverage queue.db
python -m scout run queue.db --budget 1
python -m scout report queue.db --run-id 2 -o review.html
python -m scout history queue.db
```

The first batch selects the draining worker. The second selects the untested
stalled worker. Open the offline report and follow the stop step into the repeating
nonempty state. The raw model violates the drain requirement. The eight-gate
assessment is inconclusive with only one engine and no human review. Across both
runs, coverage shows four current pairs, three raw passes and one raw violation.
A budget counts models. It does not cap wall time or the number of properties.

To run a specific model again after addressing feedback, use `run queue.db --model drain`.
Repeated unresolved outcomes pause automatic selection. Use `coverage` to see why
and `plan` to inspect the ranking. An empty selection will not launch a run.
[Planner policy](planner.md) describes ranking, pauses and scope changes.

## From a graph to a reviewed result

1. Choose a component and requirements from a specification or other independent
   source. Build a finite harness and justify its state keys and bounds. The
   [artifact bridge](bridge.md) can stage previously recorded Go or Rust scenarios.
   The [Python explorer](explore.md) can replay a mutable API. See the
   [cache control](../examples/lru_cache/README.md) for an executable example.
2. Follow the [manifest contract](campaign.md). Set the optional labels
   `machine`, `representation`, `configuration` on each model. The [inventory](inventory.md)
   shows observable bindings and suggestions. Review candidates against external
   requirements before including them. A property that happens to hold can be
   wrong for the intended system.
3. Freeze the snapshot with `init`. Approve every listed model explicitly. Name a
   smaller manifest if only a subset is in scope. A campaign snapshot includes
   all declared models, requirements and their canonical JSON evidence. Importing
   native recordings also requires the pinned Frontends validator. Keep the source
   revision, producer and supporting documents separately.
4. The default project backend is [portable](portable.md). With the pinned native
   engines and Frontends checkout configured, use `run queue.db --budget 2 --backend dual`.
   Native primary verdicts are checked independently by Python. Occurrence probes
   use the primary backend. A conclusive disagreement or invalid witness aborts
   the batch. An abstention remains visible. Each batch runs twice and audits
   both outputs before the database transaction commits. The resource limits
   apply per checker invocation and kind, including separate probe batches.
5. Read the [eight gates](gates.md). Generate a review worksheet with
   `python -m scout review-template queue.db --run-id 1 -o reviews.json`.
   The worksheet deliberately has pending decisions which cannot pass validation.
   Enter your reviewer name, decisions and specific evidence, retaining only
   reviewed pairs. Run the same selection with `--backend dual --reviews reviews.json`.
   Scout does not attest to the identity of a reviewer or the truth of a note.
6. Use `export queue.db --run-id 1 -o run.json` to retain a JSON record of both
   ledgers, their audits, the review array and the gate assessments. Keep the
   database and run files private when they contain sensitive observations.
   The database stores both witnesses and metadata. It is a trusted local file.
   Digests detect accidental changes, and do not provide authentication.

## Check a change

Edit a separate manifest, record a new producer revision, replace the changed graph
and update its digest. Retain model IDs across revisions of the same model.
Keep independent scenarios under distinct IDs. Then run

```sh
python -m scout expand queue.db updated/campaign.json --model drain --model stalled
python -m scout plan queue.db --budget 2
python -m scout run queue.db --model stalled
python -m scout regress queue.db --baseline 2 --run-id 3 --fail-on-review -o changes.json
```

The IDs above assume the two initial runs only. Check `history` first. Compare
the same selection across revisions. Omitted pairs are reported as removals.
Expansion appends a complete manifest revision. It preserves historical evidence,
marks changed pairs stale and invalidates human decisions bound to the previous
manifest. The [revision comparison](campaign-diff.md) distinguishes an edited
claim, changed limits or different checker from a new violation. Inspect the
raw and gated fields together.

Use `--fail-on-review` with `run` and `regress` in CI. Exit 1 means review
is required and the result was retained. Exit 2 reports invalid input, an empty
automatic selection, a checker failure or an I/O error. If writing an optional
output failed after commit, check `history` before retrying.

## What remains open

The inventory starts from reviewed models. Repository-wide discovery of all state
machines, proofs of completeness of harness state and automatic evidence of
source fidelity remain open. The existing source discovery commands feed the campaign through explicitly chosen recordings.
The planner cannot infer an omitted requirement or a missing configuration from
a passing run. The current SQLite implementation loads prior ledgers into memory
during planning. Use it for bounded projects and keep a backup of the database.
