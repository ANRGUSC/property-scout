# Campaign 2.2

The release goal is a dependable workflow for bounded functional assurance on
explicitly selected, local finite models. Version 2.1 provides branching and
mapped client-history commands and a separate persistent campaign. Version
2.2 will join these pieces while preserving earlier evidence.

## Acceptance criteria

| Workstream | Gate |
|---|---|
| Integrated evidence | Require explicit local specifications and approved model revisions. Retain bounds, checker identities, raw findings and digests. Incomplete observations remain incomplete. No raw observation confers human qualification. Audit, export and resume must preserve existing evidence. |
| Adoption | Three locally reproducible functional examples, expected results established by separate specifications, positive controls and a documented limit. Verify the installed CLI and retain the observations. |
| Evaluation | Freeze properties, scope, oracle, acceptance rules, cost definitions and a strong per-model checkpoint baseline. Report both strengths and losses. Measure computer cost separately from review actions and any observed human or inference costs. |

The work concerns explicit bounded functional specifications. It does not
establish arbitrary implementation correctness. A model is still an abstraction,
and the scope and observation mapping remain the responsibility of its author.
The existing v2.0 timings and v2.1 controlled study are historical evidence.

## Release gates

- Maintain the portable install and v2.1 command meanings.
- Verify an unchanged native pin and run the old conformance and replay suites.
- Verify the newly added evidence and model binding, including incomplete results.
- Reproduce example and evaluation verdicts independently from timing noise.
- Test the source archive and wheel, including real upgrade from 2.1.
- Report exact scope, measurements and remaining gaps. Require hosted campaign
  and distribution CI on the candidate. A publication workflow may only run on
  the tested main commit after merge.
