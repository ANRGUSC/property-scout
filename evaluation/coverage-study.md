# What does occurrence coverage add to trigger counts?

All eight intentionally problematic claims had a reachable designated trigger.
Occurrence coverage flagged six of them. It missed a tautology and a duplicate
conjunct. On the 17 original model–requirement pairs, coverage added one review
item about a scheduler that always completes. That finding concerns how much a
requirement demands of a model. It doesn't imply faulty scheduling.

## Replay

Run from the repository root with Python 3.11 or newer. The first command uses
only Python. The second also needs both [native engines](conformance.md).

```sh
python -m evaluation.coverage_study
python -m evaluation.coverage_study --native
```

The [control definitions](coverage_controls.py) were committed before
measurement. The runner checks the file digest, reads the existing queue and
scheduler fixtures, and regenerates the OrderedDict cache graphs. It runs the
same manifest and approved graph twice per backend, once with trigger counts
alone and once with coverage enabled. It prints the graph and checker digests,
every trigger count, review reason, occurrence path, replacement and outcome.
A difference from the predictions or between engines produces a nonzero exit.

## Observations

Python 3.12.16 and Frontends v0.3.0 on Linux x86-64 gave the following counts.
Each model–requirement pair counts once, even if several of its occurrences
were insensitive. Four primary violations and two AG EF checks were ineligible
for coverage. Two eligible capacity claims had no declared trigger.

| Group | Pairs | Eligible | Trigger missed | Coverage flagged | Added to review | Sensitive leaves | Insensitive leaves |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing examples | 17 | 11 | 1 | 2 | 1 | 17 | 2 |
| Deliberately problematic | 8 | 8 | 0 | 6 | 6 | 11 | 12 |
| Intentionally scoped | 2 | 2 | 0 | 1 | 1 | 5 | 1 |
| Total | 27 | 21 | 1 | 9 | 8 | 33 | 15 |

All 27 primary verdicts were unchanged when enabling coverage. The two
backends agreed with each other and with the hand predictions on every
primary verdict, trigger category and all 48 leaf outcomes. No query was
inconclusive. One scheduler claim already had a missed trigger, so nine
coverage flags added eight distinct cases to review.

A probe strengthens one occurrence while keeping the other occurrences
fixed. In left-to-right leaf order, **S** means the stronger claim fails and
**V** means it still verifies. Trigger hits count reachable states or edges
carrying the designated atom. Every primary claim below verified.

| Added control | Model | Hits | Leaves | Interpretation |
| --- | --- | ---: | --- | --- |
| impossible-conjunction | drain | 3 | SSV | Stop is issued only before the queue is stopped. |
| duplicate-disjunct | drain | 3 | SVV | Either copy of empty suffices. |
| masked-empty | drain | 3 | SSV | The next state is already stopped. |
| tautology | drain | 3 | SS | Stopped implies itself. Neither occurrence can be independently strengthened. |
| duplicate-conjunct | drain | 3 | SSS | Either copy forced false makes the conjunction false. |
| impossible-hit | lru | 6 | VVV | A hit cannot require eviction. |
| masked-victim | lru | 6 | VVV | The capacity bound alone satisfies the disjunction. |
| repeated-clear | lru | 10 | SVV | Clear appears in both the guard and the conclusion. |
| nonempty-stop | drain | 3 | SVS | The intentional nonempty qualifier can be dropped here. |
| joint-claim | lru | 6 | SSS | An eviction must satisfy both the victim and capacity checks. |

## How to interpret a warning

The original scheduler enables one admission and always finishes. Replacing
the admission guard with true leaves the completion claim verified. The model
may need a schedule where admission makes a difference, or the author may
want the stronger unconditional guarantee. The no-admission fixture gives
the opposite result. Its admission trigger has zero hits and the completion
consequent is insensitive.

The nonempty qualifier in the scoped queue control also warrants a judgment
call. An author may deliberately promise less than this model delivers.
Counting either this or the normal scheduler warning as a defect would risk
a false positive. Conversely, the tautology and duplicate conjunct show why
sensitivity alone cannot certify a useful requirement. The cases were
chosen to illustrate these distinctions. They provide no population estimate
of precision, recall, or developer productivity.

## Follow-up after inspecting the misses

The inventory and the persistent non-vacuity gate now also flag syntactically
identical operands of conjunction, disjunction and implication, and complementary
Boolean operands of conjunction or disjunction. These local rules flag both
missed controls. They were added after observing the outcomes. The table above
retains the original occurrence-only results. Test these additions on independent
inputs before drawing broader conclusions.
