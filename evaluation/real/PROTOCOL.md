# Interrupted verification on actual container APIs

## Scope and separation

The [contract](CONTRACT.txt) fixes 20 bounded policies, three capacities,
three separately written runtime implementations and five claims. All 180
implementation configurations are in scope, 900 distinct implementation-claim
cells. This is a finite experiment on teaching adapters using actual
standard library containers. The runtimes implement the same policies and
are correlated. Also report policy, capacity and claim counts collapsed
across runtimes. Never count aliases as independent protocol discoveries.

The oracle author received the contract without solver code, implementation
sources or results. Implementation and harness authors did not see labels.
An independent adjudicator must agree on all raw prefixes, reachable
transitions, claim formulas and predictions before scoring. The separation
is procedural in a shared workspace. Freeze predictions and rules in Git
before the first scored run. Verify every required graph configuration
without a budget separately, including the native and portable witnesses.

## Comparison fixed before measurement

Use one approved campaign with 20 work orders. One work order is the nine
implementations and capacities of one policy. Sort policies by SHA-256 of
their names, then take model IDs in lexicographic order within the policy.
Every workflow gets the same next request, models and dual checking limits.
No verdict-dependent selection. No inference calls or human operator steps
during timed execution. Include startup, database management, both checker
passes, sensitivity probes and built-in ledger audits. Measure CPU for all
worker processes including completed children, and wall time. Time common
preparation and independent review separately.

- **Previous project workflow** is the unmodified main branch at
  2ac67c9e5fae06c3ebf16d131f1372cbd843532d. Use one standard multi-model
  project run per work order. Resume at the first absent saved result.
- **Candidate** uses a named batch per work order and resumes its checkpoint.
- **Checkpoint control** gives the previous code an external orchestrator
  using separate one-model runs and the same ability to inspect saved
  results. This isolates the effect of transaction granularity. Report it
  even if it ties or beats the candidate.
- **Uninterrupted control** runs the previous workflow and candidate with
  one continuous allocation. Both should score all 900 decisions.

The primary stress condition simulates a pool of preemptible workers.
Use 360 model passes per arm, the cost in primary and mandatory repeat
passes of one complete sweep without interruption. End each worker before
its next model pass at these successive allocations, truncated at 360
passes total. The final partial window also ends at a pass boundary.

    19 34 22 27 31 21 29 33 25 23 30 28 24 32 20 26

Each window permits at least one complete work order before truncation.
The worker has no advance notice of its exit. A pass includes five claims,
both checkers and ordinary sensitivity probes. A repeated pass means the
same model and phase (primary or mandatory repeat) was actually run again.
Do not charge mandatory repeats as duplication. Only committed results
count. Record every attempt including the final unfinished work order.
Also report completed cells at the smaller measured CPU budget across the
two primary arms. Wall times are diagnostics on the shared host.

Score a cell only when its observed and repeated dual results match the
independent contract, the trigger is exercised and all returned violations
replay. Missing, unsupported, inconclusive or conflicting answers earn no
credit. Require zero unexplained mismatches, no false promotions and a
successful complete sweep. Raw evidence does not confer human approval.

The targets are at least 30% relative growth in validated cells and 50%
relative reduction in duplicated passes against the previous multi-model
project workflow. A zero denominator is undefined. Report results on equal
pass budgets and the CPU sensitivity check. A pass under this stress model
cannot establish a gain in general agent productivity, against the original
pre-project solver at 65786c2, against the external checkpoint control, or
on deployments with a different interruption rate. Retain the earlier
saturated pilot as contrary evidence. Independent release review and hosted
CI are separate gates.

## Follow-up performance measurement

The first run exposed a cost problem. At 360 passes the checkpointed arm
completed more work orders but its measured CPU time was higher. An
especially slow worker used 8.38 CPU seconds in one 31-pass window. That
observation stays in the first report. A separate profiling run overlapped
the initial experiment. Do not use that run as a clean timing estimate.

Before testing the optimized candidate, retain the same inputs, labels,
order, budgets, adverse schedule and checkpoint comparison. Run the primary
pair three times on the optimized code with no profiling in those workers.
Alternate the arm that goes first. Record all three runs, including CPU
costs and any failures. Compare the median of the three per-run matched-CPU
effects and report the range. Also include a sensitivity check that charges
the full independent scoring time before awarding any credit. Do not reset
the first measurement or claim an advantage over per-model orchestration.
A second unchanged-data measurement with no interruptions is required.

## Startup and review sensitivity

The original workers used -B, which inhibits bytecode writes while permitting
reads. The working checkout could have bytecode absent from a fresh archive.
Run one additional batch-first pair with an empty Python bytecode cache path
per allocation for both arms. Keep the previous results intact. This controls
Python bytecode reuse only. The filesystem cache is shared.

If changing offline replay performance, preserve the worker timelines. Recheck
the same stored databases for both primary arms of each optimized pair and
the extra pair with the same new auditor. Use the median of three reviews
per database, alternating order, and reserve each entire review cost at
the matched budget. Require all event counts, verdicts and replays to
agree. Report separately from the original timings as a post hoc test.

## Final paired confirmation

After reducing repeated checker hashing and manifest parsing, repeat the
primary interrupted comparison three times with an isolated empty Python
bytecode cache in every worker. Keep all checker passes, per-step identity
checks, full review, independent replay, approvals, scheduling and inputs
unchanged. Previous project runs first, then batch first, then previous
project first. Report the median and range with and without full review
and retain all prior measurements. Use the same adjudicator on both arms.

## Post-RC2 replication

Repeat the cache-isolated confirmation exactly once on the review and
checkpoint optimizations following 521d80e. Use the same data, three
paired trials, fixed order, CPU accounting and review-inclusive cutoffs as
the previous confirmation. The decision statistic is the median relative
change including full independent review. Require at least 30% more
validated cells and at least 50% fewer duplicate passes. Keep the RC2
results visible alongside the replication. Do not select among trials.
A positive result is limited to the previous multi-model project workflow.
Report separately the effect of expanding a manifest under the original
operator script, including the stable partition control.
