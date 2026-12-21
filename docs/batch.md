# Resume an interrupted campaign

A named batch fixes an ordered subset of models already approved in a
[local project](projects.md). Every model gets its own retained run ID.
A checkpoint means both passes, audits and gate decisions were committed.
It says nothing about whether the requirements passed.

## Try a handoff

In a checkout with Python 3.11 or newer, choose a fresh database name.

~~~sh
python -m scout init queue.db examples/requirements/campaign.json --model drain --model stalled
python -m scout batch queue.db --name queue-demo --budget 2 --plan-only
python -m scout resume queue.db --name queue-demo --max-models 1
python -m scout handoff queue.db
python -m scout handoff queue.db --name queue-demo -o progress.json
python -m scout resume queue.db --name queue-demo --deadline 600
python -m scout history queue.db
python -m scout report queue.db --run-id 2 -o review.html
~~~

The first worker commits the draining queue. The named handoff shows
`next_model` as `stalled` and records run 1. The second worker commits run
2. In the report, follow the stop step into the loop with an item left in
the queue. Both passes report a raw violation of `drains-after-stop`.
Without independent checker agreement and human review, the gated result
is inconclusive. Repeating the final resume adds no runs.

## Plan and budget

- Omit `--plan-only` to begin immediately. Use repeated `--model` arguments
  for an explicit order or `--budget N` to take up to N [planner](planner.md)
  choices once. Other runs cannot reorder this plan. The planner can pause
  unresolved pairs. An empty selection requires inspecting coverage.
- Each model runs every requirement, twice. `--max-models N` limits new
  models for one invocation. `--deadline N` stops dispatching new models
  after N elapsed seconds. The active model, lock waits and final reporting
  can extend past that deadline. Use `--seconds` and `--product-limit`
  when creating the batch to set per-checker invocation limits.
- The plan stores the manifest version and digest, ordered selection,
  backend, checker digests, resource limits and review array. Dual checking
  requires the native engines and the portable checker. Use `--reviews` only
  with completed [review entries](gates.md). Resume reads the stored array.
  To change any frozen setting, create a new name. A name starts with a
  letter and accepts letters, digits, underscores and hyphens up to 64
  characters in total.

## Recovery and review

Run `handoff DB` to find names and progress. Use `handoff DB --name ID` for
the exact plan hash, completed run IDs and digests, raw, repeat and gated
decisions, review queue and pending models. Use `export DB --run-id N` to
inspect both ledgers for a specific run. IDs may have gaps if other work
ran in between. The database holds the checkpoints. The JSON summary is a
point-in-time view and omits the review text. Keep sensitive data local.

Each step acquires a SQLite writer lock before selecting the next model.
The run and checkpoint share one transaction. A crash before commit can
cost one model of computation. A crash after commit, even before printing
the result, preserves that exact run. Concurrent resumes serialize. If
SQLite reports a busy writer, wait for the active model and retry. The
lock also delays other writes to this project. Use a local filesystem with
reliable SQLite locking.

After interruption or an output failure, inspect the handoff and run
`resume DB --name ID`. If creation was interrupted before the plan committed,
the name will be absent and creation can be retried. An expansion marks
the old plan stale. Its checkpoints remain available for historical review.
Pending work requires the original version and checker digests. After
expansion create a new plan. For a changed checker restore the original
checker or create a new plan. Retained evidence is scoped to the supplied
finite models.

The default exit code for a successful pause or completion is 0.
`--fail-on-review` exits 1 for pending work, stale versions or any decision
requiring review. On the catalogue it checks all listed batches. Invalid
inputs, checker errors and output failures exit 2. Ctrl-C exits 130.
