# Does resuming a batch save useful work?

A worker receives nine models, completes both checker passes for some and
loses its process. How much independently validated evidence survives?
The [protocol](PROTOCOL.md) fixes the workload, interruptions, scoring and
controls. The [contract](CONTRACT.txt) specifies the five properties. The
[oracle predictions](predictions.json) were committed before scoring.

## 2.0.0 replication

The [three post-RC2 runs](results/replication.json) repeated the same
predeclared protocol, retaining the original [RC2 run](results/confirmation.json).
The [measured commit](https://github.com/ANRGUSC/property-scout/commit/19c43988ab2f118d0bd74c4d1f1eb9dae5aebf73)
reuses repeated tableau expansions within a formula, conserves the same
resource charges, and reduces ledger and checkpoint overhead. At equal
CPU including full review, the previous runner retained 585 cells in
each run. The batch retained 845, 845 and 880 with 8 duplicate passes
versus 112. Median coverage gain was 44.4% (44.4–50.4%). The lower
costs were 11.620, 11.465 and 11.414 CPU seconds. The median gain before
charging the independent audit was 50.4%.

Run `python -m evaluation.real.confirm evaluation/real/results/replication.json`
to check the new arithmetic. The report generator uses this replication.

## Main result

At the same budget of 360 model passes, saving each model yielded **50.4%
more validated decisions** and **92.9% fewer duplicate passes** than the
previous multi-model project workflow. Both pass-budget targets hold for
this schedule. An operator already using one-model transactions gets the
same result as the batch. Without interruptions both runners finish.

| Workflow | Validated / 900 | Collapsed / 300 | Duplicate passes |
|---|---:|---:|---:|
| Previous project, one commit per work order | 585 | 195 | 112 |
| Candidate batch | 880 | 300 | 8 |
| Previous project with external per-model checkpoints | 880 | 300 | 8 |
| Previous project, uninterrupted | 900 | 300 | 0 |
| Candidate batch, uninterrupted | 900 | 300 | 0 |

A duplicate repeats a model and phase. The mandatory second phase is
useful work. Committed decisions include verified and refuted requirements.
Each cell must agree with the oracle, exercise its trigger and survive two
checks with each engine. Every violation trace must replay. The full sweep
gave 636 verified and 264 violated requirements with 1,056 violation
replays. A policy that rejects A when full intentionally violates keepsA.
These are decisions about bounded policies. They do not establish defects
in the libraries. No human review is inferred from checker agreement.

The [historical comparison](results/historical.json) also scores 880 with
8 duplicates using the earlier LTL executable, an added reachability
traversal and external checkpoints. Its evidence differs from dual checking
and its cost is not interchangeable. The [earlier pilot](../v2/pilot/README.md)
saturated in all four arms. Neither experiment shows a general productivity
gain over the original workflow.

## What was tested

Three teaching implementations use Python, C++17 and Rust containers. The
[capture](CAPTURE.md) repeats all 140,580 input histories through depth four
in reverse order. The adjudicator checks every observation against an
independently written state transition function and reconstructs 2,544
states and 12,720 transitions. Every configuration has a complete outgoing
action set under the ordered-contents abstraction. Histories beyond depth
four and hidden implementation state are outside the empirical check.

There are 20 combinations of insertion and overflow policy, three capacities
and five requirements. Collapsing the implementation language counts a
policy/capacity/claim once if at least one runtime covered it. The 900
implementation decisions share structure. Authors worked separately on the
oracle, implementations and worker in a shared workspace. There was no
physical isolation or external human adjudication.

## Reproduce

Use Linux, Python 3.11+, g++, rustc, the [pinned native tools](../../docs/projects.md)
and a full Git checkout containing the previous commit. Use fresh paths.
The sweep starts a single batch, stops after five models, resumes and
independently scores every committed cell. The paired runs also force
process exits and record every allocation.

```sh
python -m unittest evaluation.real.test_oracle evaluation.real.test_score
python -m evaluation.real.sweep
python -m evaluation.real.capture data
python -m evaluation.real.adjudicate data
python -m evaluation.real.trials data paired
python -m evaluation.real.report data paired -o paired/report.json
python -m evaluation.real.retest data rounds
```

Preserve the window logs and databases. CPU and wall times vary by machine.

## CPU sensitivity

The [first trial](results/initial.json) validated 395 vs 585 at equal worker
CPU, or 355 vs 585 after charging review. A profiling job overlapped that
measurement. After optimizing snapshot loading and simple local invariants,
[three paired rounds](results/optimized.json) gave a median coverage gain of
41.0% (40.2–50.4%) at equal worker CPU and 28.2% (26.5–37.6%) after reserving
the entire review time. Duplicate passes fell 92.9% across all three rounds.
The latter median misses the 30% coverage target. These runs could have read
cached Python bytecode only for the candidate. Current workers isolate cache
paths for both workflows.

The [additional cold pair](results/cold.json) validated 675 vs 585 at equal
worker CPU (+15.4%) and 630 vs 585 with review (+7.7%). This run used separate
empty bytecode cache directories for each worker, including the standard
library. Both coverage comparisons miss the target. The pass-budget result
is unchanged. The records include the entire worker startup and termination
CPU per window. Times for the shared capture and contract audit are separate.

Run `python -m evaluation.real.timing audit evaluation/real/results/timing.json`
to reconstruct the schedules, CPU cutoffs and effect sizes for all five
measurements without running the checkers. The [event file](results/timing.json)
contains each phase start, committed group and total worker CPU. The audit
relies on recorded clock and review values. It cannot authenticate the host
clock or validate the contents of the databases.

## RC2 cost comparison

We reduced repeated manifest processing in the offline auditor. As a
[post hoc sensitivity check](results/review.json), we re-reviewed the
existing databases three times per arm. Keeping the original worker
timestamps and reserving median review cost gave +35.0% coverage on the
three optimized rounds and +9.4% on the isolated pair. This calculation
does not replace the original measurements.

We then changed native identity checks to reuse digests only on byte-for-byte
equality after reading the entire file. Both arms received the same updated
auditor. Three new [paired trials](results/confirmation.json) on
[37a2b24](https://github.com/ANRGUSC/property-scout/commit/37a2b24532fb6e7795b32f11ecdec4204862717c)
used isolated bytecode caches. The previous runner retained 585 decisions
with 112 duplicate passes at each cutoff.

| Trial | Batch at matched worker CPU | Batch after including review | Gain including review | Duplicates |
|---|---:|---:|---:|---:|
| Previous first | 785 | 745 | 27.4% | 8 |
| Batch first | 715 | 705 | 20.5% | 8 |
| Previous first | 880 | 865 | 47.9% | 8 |

Median validated coverage grew **34.2%** (22.2–50.4%) at matched worker CPU
and **27.4%** (20.5–47.9%) including full review. The latter misses the
30% target by 20 decisions at the median. All three reduced duplicate
passes by **92.9%**. These are descriptive effects from three trials on
one shared machine. The budget is the smaller recorded cost in each pair.
The review sensitivity reserves the entire independent review cost before
crediting any work, even for the arm truncated at that cutoff. Capture
(3.72 CPU seconds) and independent validation of the common histories
(1.54 CPU seconds in the initial separate audit) are shared inputs. The
test uses no inference or human interventions during execution.

## Inspect the records

The interactive report lets you move the CPU cutoff from zero to the full
matched budget for each pair. The file works offline. To reproduce the
final experiment use a fresh destination for both the output and logs.

```sh
python -m evaluation.real.rescore evaluation/real/results/review.json
python -m evaluation.real.confirm evaluation/real/results/confirmation.json
python -m evaluation.container_report report.html
python -m evaluation.real.confirm fresh.json --run data new-runs
```

The first two commands check recorded timing arithmetic. Source and engine
digests in the final report describe the measurement commit. Comparing
them with a local build is a separate check. All final-window phase and
commit events are embedded in the final JSON file.
