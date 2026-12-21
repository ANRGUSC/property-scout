# Finite control benchmark

Can three ways of running the same checks reproduce 300 explicit predictions,
including the difference between a possible outcome and a guaranteed one?

[Recorded run](results.json) on 20 synthetic machines across work, home, travel
and media, each with five configurations and three checks. The comparison uses
the same frozen inputs and formula batches. The direct arm invokes the native
Frontends client through `scout.engine.run` without the campaign planner. The
portable arm uses the Python checker. Dual campaigns run both checkers.

| Arm | Matched predictions | Verified | Violated and replayed | Secondary replays |
|---|---:|---:|---:|---:|
| Direct Frontends | 300/300 | 220 | 80 | — |
| Portable campaign | 300/300 | 220 | 80 | — |
| Dual campaign | 300/300 | 220 | 80 | 80 |

The result measures agreement on supplied formulas over small finite graphs.
The three arms share inputs and some checking code. The 300 decisions reuse three
property patterns. They provide no estimate of agent productivity, novelty,
coverage of real implementations or generalization to new protocols.

## Reproduce

Use Python 3.11+ from the repository root. The portable run needs no native tools.

```sh
python -m evaluation.v2 run
python -m unittest discover -s tests -p 'test_benchmark_v2.py' -v
```

For all arms, follow the [repository setup](../../README.md) for Stateright
Frontends at `94417d7d7a6c2ba6d3488f12ac5584562983e4d9`, with `SR_HOME` set
and both `stateright-engine` and `stateright-upstream` on `PATH`.

```sh
python -m evaluation.v2 run --native --evidence rerun/v2 -o rerun/v2-summary.json
```

Use fresh paths. Each machine directory contains the contract, graphs,
manifest, direct results and campaign ledgers. The runner replays direct
violations and audits campaign ledgers against the approved inputs. It also
requires an ordered bisimulation for each reference and parity pair. The
summary includes checker hashes, decision digests and any mismatched labels.
Engine hashes can differ between builds. A mismatch or inconclusive verdict
exits 1. A missing checker or failed audit stops the run.

Each checker gets the same 30-second budget per graph and query kind and a
requested product limit of 100,000 nodes. The native upstream recovery wire
protocol omits the product bound. The portable checker has its own expansion
limit. Dual campaigns perform two checks per batch and use additional compute.

## What each control tests

The [fixtures](fixtures.py) specify transition tables, an initial request edge,
a required next state and a goal. The 20 reference graphs have four to seven
reachable states and distinct ordered successor tables even after dropping
labels. A terminal state repeats without events. No fairness is assumed.

| Configuration | Required next state | Goal guaranteed after request | Goal reachable from every state |
|---|---|---|---|
| Reference | Yes | Yes | Yes |
| Same behavior with a hidden parity bit | Yes | Yes | Yes |
| Request skips the required state | No | Yes | Yes |
| Retry can continue forever | Yes | No | Yes |
| Stop reaches a terminal non-goal | Yes | No | No |

For example, a print job can re-enter the queue after recalibration indefinitely.
A route to printing still exists, so recovery passes while guarantee fails.
Discarding the job reaches a state with no route to printing and fails both.
Every request trigger is reachable. In the references, the interval after the
request and before the goal is acyclic. The parity encoding duplicates states
without changing enabled choices or observations.

[Predictions](oracle.py) were committed in [the freeze](frozen.json) before
running the checkers. The freeze pins the split, all predictions and each
manifest digest, which includes the formulas and graph digests. The CLI checks
these pins before generating tasks or scoring. The same team authored the
fixtures and oracle. The freeze guards against drift and does not establish
independent review.

## Separate exercises and evaluation keys

```sh
python -m evaluation.v2 export rerun/tasks --split heldout
python -m evaluation.v2 charters rerun/keys --split heldout
```

There are 16 development machines and four held-out machines, one per family.
All five configurations of a machine stay in the same split. Use `--split dev`,
`--split heldout` or the default `all` with any subcommand. Each exercise has
a contract, campaign manifest and five graph files with opaque IDs. Give
solvers only these exercise directories. The separately generated evaluator
charters contain answers, requirement pins and reasons for negative controls.
The answer keys and generator are public in this checkout. Any blinded exercise
requires separating the solver from them. The checker comparison above includes
both splits.

## Score paired submissions

```sh
python -m evaluation.v2.score A.json B.json C.json D.json
```

Each input is a JSON array with at most one row per held-out decision.
A row has exactly four string fields, for example
`{"machine":"garden","model":"case1","requirement":"post","status":"Inconclusive"}`.
Allowed statuses are `Verified`, `Violated` and `Inconclusive`. The scorer
reports correct, incorrect, missing and inconclusive counts out of 60 per arm
and lists all mismatches. It exits 0 for complete agreement with the freeze,
1 for unmatched decisions and 2 for invalid input, including duplicates or
out-of-scope keys. This score covers raw verdicts only. Assess replay, reviewer
work, repeated runs and timing separately.
