# Comparing native and portable campaign checkers

Run the suite from the repository root with Python 3.11 or newer. Set
`SR_HOME` to the Stateright Frontends checkout. Put `stateright-engine`
and `stateright-upstream` on PATH or use `SCOUT_ENGINE` and
`SCOUT_UPSTREAM` to select the two executables. The
[campaign workflow](../.github/workflows/campaign.yml) shows how to install
the pinned dependencies.

```sh
python -m evaluation.conformance
python -m evaluation.conformance --full
python -m evaluation.conformance --full --case spine-6-Tlc
```

The last command isolates one graph and termination mode. Use the same
`--full` setting as the original run so the formula batch matches.

## What the comparison checks

Each pair uses the same graph, formula and fairness assumptions. The portable
checker and the native checker each receive a separate graph copy. Native LTL
uses Stateright-TL. Recovery uses upstream Stateright to check whether every
reachable state has a path to the goal (AG EF). The suite checks both
counterexamples against the original graph with [Scout's witness
interpreter](../docs/witness.md). Different valid counterexamples are allowed.

A disagreement, inconclusive verdict, missing or extra answer, invalid witness
or failed hand-checked control stops the run with a nonzero status. The output
digest covers the ordered inputs and verdicts. It omits the choice of witness.

| Suite | Graphs | Modes | LTL | LTL with fairness | Recovery | Total pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Smoke | 7 | 2 | 44 | 24 | 2 | 980 |
| Full | 295 | 2 | 108 | 24 | 2 | 79,060 |

The three query counts apply to each graph in each mode. Both suites exercise
state and step observations, nested temporal operators, until and weak until,
multiple roots, parallel edges, deadlocks and permuted state IDs. Hand-checked
controls distinguish three behaviors.

- In `finish`, the only explicit step reaches the terminal goal. Under
  `Terminal` every run takes that step. Under `Tlc` the initial state can
  stutter indefinitely.
- In the same model, recovery to the goal holds in both modes. Returning from
  the terminal goal to the initial state is impossible.
- In `intermittent`, one step is enabled only on alternate visits along the
  avoiding cycle. Under `Terminal`, strong fairness forces progress and weak
  fairness permits the cycle. Under `Tlc`, stuttering forever where the step
  is disabled still permits avoidance under strong fairness.

The full suite adds all 16 directed edge sets on two states crossed with all
16 assignments of two state predicates. Edge observations and root choices
follow fixed rules. It also adds 32 seeded graphs of three to nine states and
64 seeded formulas up to depth four. These cases provide regression evidence
for finite graphs. They do not establish general equivalence of the checkers
or fidelity of a model to an application.

## Recorded full run

With Python 3.12.16 and the pinned Frontends v0.3.0 Linux engines, the two
checkers agreed on 28,724 verified and 50,336 violated pairs. Both witnesses
for each violated pair replayed, giving 100,672 successful validations.
Two full runs produced the same input and verdict digest
`a75b87ca3e4c85ebcde3512c822bbb92d1ae2dd939d21d2c728bfdd388166c0f`.
