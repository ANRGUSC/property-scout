# Campaign 2.4 evaluation design

Freeze the discovery code and independent reference set before scoring.
Use ten additional local public API cases, each with three bounded graphs
and six meaningful event guard or effect obligations written by an evaluator
who has seen neither rankings nor miner source. No dynamic network services.
Record a deterministic replay recipe, input digests, operation bounds and
limitations. Each case contributes equally. The previous five cases remain
development data. No case may be removed after seeing results.

Compare 2.3 on graph A with multi-configuration induction on A and B. Test
both frozen rankings on C. This compares workflows with different evidence
budgets. Never pass references, specification annotations or target C to
the miners. Use the same vocabulary on all configurations. Score the first
ten suggestions without replacement. Require exact guard/effect identity
and exercised triggers for reference credit. Count a reference once.
Report recall out of 60, precision out of the actual suggestions and the
number of empty slots. A suggestion transfers only if its trigger occurs
and the portable checker verifies it on C. Report violations, absences
and inconclusive checks separately. Validate references on all graphs.
Exclude no failed reference silently. Keep richer temporal forms separate
from this immediate-effects comparison.

Goals are 80% recall, 60% reference precision and 95% transfer. These
are targets, not acceptance conditions or reasons to tune on these cases.

For authoring, randomize which worker gets suggestions per case with a
balanced allocation. Both workers receive the same English tasks and atom
names. Time each packet from first read through answer write. Compare only
equal deliverables, count manual entries and include the cost of ranking.
Report incorrect entries, review burden and setup separately. Target a
50% reduction. AI trial timings cannot measure human savings. Preserve
the raw answers and timing observations.

Worker A receives suggestions for zero-based positions 9, 2, 1, 4 and 5
in sorted case order (first half of Python Random(2401).shuffle on
range(10)). Worker B receives the complement. Neither writes the adapters.
Record answers before revealing correctness. Time any correction separately.
