# Three local verification examples

Run these examples from a Property Scout checkout with Python 3.11 or later.
Each case supplies an executable, project-owned state machine, a contract,
and reference checks that use the public states or actions. Each case has a
baseline, a legal control that still satisfies the main requirement, and a
comparison profile that challenges it.

```sh
python -m examples.v22_adoption local-adoption --portable --verify-reference
```

Use a fresh output directory. Use `--case scheduler`, `--case queue`, or
`--case document` to run a single component. The command returns success
when the expected outcomes are reproduced, including expected violations.

For native temporal and register checking, use the matching release binaries
and checkout from the [native setup guide](../README.md#native-setup). The
recorded results used Stateright Frontends v0.4.0.

```sh
export SR_HOME=/path/to/stateright-frontends
export SCOUT_ENGINE=/path/to/stateright-engine
export SCOUT_HISTORY=/path/to/stateright-history
python -m examples.v22_adoption local-adoption-native --verify-reference
```

The portable run uses Scout's Python LTL and recoverability checker. The
reference oracle checks the document histories in both modes. The native run
also checks the same histories with Stateright's register checker and compares
the projected operations and verdict for every path.

## Scheduler capacity

Three jobs are queued initially. Each job can start when an admission slot is
available and can finish once running. The contract permits two running jobs
at a time and requires all jobs to finish on every execution. It has no
arrival, retry, or idle actions.

| Profile | States | Peak running | Capacity verdict | All jobs finish |
| --- | ---: | ---: | --- | --- |
| Two slots | 26 | 2 | Verified | Verified |
| One slot | 20 | 1 | Verified | Verified |
| Three slots | 27 | 3 | Violated | Verified |

The reference replays the launch and finish actions as changes to each job's
status. It counts the assignments possible at the observed peak and checks
every available launch and finish choice. At three slots, launching jobs 1, 2,
and 3 reaches the single over-capacity state. The one-slot control completes
all three jobs and never reaches the two-worker boundary.

## Bounded queue and waiting

A producer publishes items 1, 2, and 3 into a queue of capacity two. The worker
serves them in publication order and can pause once while an item is buffered.
Staffed resume allows waiting or resuming. Automatic resume removes the wait
self-loop. Maintenance hold leaves the paused worker waiting throughout the
modeled interval. No fairness is assumed.

| Profile | States | States with no route to completion | Completion possible from every state | Completion on every execution |
| --- | ---: | ---: | --- | --- |
| Staffed resume | 22 | 0 | Verified | Violated |
| Automatic resume | 22 | 0 | Verified | Verified |
| Maintenance hold | 14 | 5 | Violated | Violated |

All three profiles preserve FIFO and reach capacity two. The reference
replays publication and delivery counts, searches forward from every state
for a completed delivery, and separately checks whether all successors
eventually lead to that outcome. For staffed resume, a wait loop supplies
a universal-eventuality witness while the resume action supplies a route
to completion from the same state.

## Document revisions

The document register starts at revision zero. One client writes revisions
1 and 2 in order. A separate client reads twice. Each operation has a call,
an internal step, and a return. A live read samples during its internal
step. The control samples at invocation, another valid instant between call
and return. The comparison pins reads to revision zero and evaluates those
observations against the live register contract.

| Profile | States | Complete histories | Register violations |
| --- | ---: | ---: | ---: |
| Live sample | 63 | 924 | 0 |
| Sample at invocation | 77 | 924 | 0 |
| Pinned to revision zero | 49 | 924 | 662 |

The reference independently parses the call and return labels, audits all
924 interleavings of six writer and six reader steps, and tries every order of
the four operations that respects completed-before-invoked precedence. An
older read can be legal if its call overlaps the write. The report retains
one such history and a path to a pinned-read violation. All captured paths
have four completed operations within the 12-step and 1,000-path bounds.

## Retained evidence

`report.json` records graph identities, state and edge counts, model bounds,
fairness, oracle results, checker verdicts, and witnesses. Model and witness
paths are relative to each component's directory. `summary.json` retains a
stable projection of those observations for comparison with
[`expected-outcomes.json`](../examples/v22_adoption/expected-outcomes.json).
Native document runs also retain each replayed path in `*.histories.jsonl`.
The graphs have a 256-state construction cap. Each temporal batch uses
10,000 product nodes and a 30-second limit. The run stops if the reference and
a checker disagree.

Each component exports a v2.1 `campaign.json` for the primary claims. A
native document run can also be replayed through the v2.1 history CLI.

```sh
python -m scout check-history local-adoption-native/document/baseline.graph.json \
  --mapping local-adoption-native/document/baseline.mapping.json \
  --max-depth 12 --max-paths 1000 -o local-adoption-native/document/replay.jsonl
```

With the unified project workflow, the generated `checks.json` adds
supplemental CTL*, recoverability, or history checks to a retained run. Approve
and select all three models when using the complete generated check set.

```sh
python -m scout init adoption-queue.db local-adoption/queue/campaign.json \
  --model baseline --model control --model comparison
python -m scout run adoption-queue.db --model baseline --model control --model comparison \
  --checks local-adoption/queue/checks.json
python -m scout export adoption-queue.db -o adoption-queue-run.json
```

Use the same native setup for the supplemental checks. The scheduler's
supplemental capacity check returns raw `Verified` and retained `incomplete`
for the two-slot and one-slot profiles because the within-limit observation
is true in every reachable state. The three-slot profile exercises that
observation in both directions and returns `violation-observed`. The project's
human review gates still apply to its primary requirements.

The evidence applies to the stated finite implementations and policies.
Real schedulers, queues, and document stores need their own observable
contract, bounds, and fidelity argument. The document model covers a single
revision register with two sequential operations per client. The queue
model covers three publications and one pause.
