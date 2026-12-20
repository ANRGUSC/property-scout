# Matched scheduler evaluation

This is a small, synthetic cohort different from the queue used to develop
the campaign. The corpus and adjudication rules are frozen before running
the comparison. It is not representative of industrial applications.

## Admission contract

Once admitted, a single job eventually finishes. The three configurations
offer, respectively, a normal schedule, persistent deferral, and no admission.
The last one should produce a checker pass with no exercised trigger, not a
functional guarantee. The finite expected results are predeclared in the
protocol: normal holds; defer violates; no-admission holds vacuously.

## Arms and interpretation

1. Direct execution through the released Stateright Frontends wire protocol.
2. The same release and the same single query per graph through Property Scout.

Use the exact same manifest inputs, environment, per-graph timeout and product
limits. Report equal or different verdicts and witnesses. Identify which
provenance, exposure and review information the tool produces automatically.
This does not measure what an experienced engineer or a coding agent could
add to the direct execution. Do not infer additional detection from reporting.

## Live agent comparison (separate, not run by this deterministic benchmark)

Use an independent case author to freeze an allowed local repository revision,
human-written functional requirements, positive/negative controls, outcomes,
and expected replay. Hold the outcomes back from both arms. Randomize which arm
runs first per pair; use isolated fresh sessions, identical model/reasoning,
inputs, time/token caps, engine and resource budgets. Permit a direct agent to
write its own reports. Record actual model, tokens, elapsed, human interventions,
proof/traces, and exact verified conditions. Score only replay-confirmed
functional outcomes; record vacuity, abstention, or missing evidence separately.
Predeclare primary tiers: verified outcomes, soundness, reproducible evidence,
then time and effort. Retain unknown costs as unknown. Do not claim superiority
unless the results support it. Use only authorized local benign components.

## Repeat the deterministic comparison

After installing both tools as in docs/campaign.md, run:

    python evaluation/requirements/compare.py

The shipped example records the output obtained with the pinned Linux engine.
Both arms agree on all three finite verdicts and replay the same functional
counterexample. Scout also marks the no-admission pass as unexercised. There is
no measured detection advantage over the direct arm, and the live-agent study
has not run.
