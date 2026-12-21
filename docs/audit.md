# Auditing a saved campaign

Use `campaign-audit` to check whether a saved ledger is consistent with the
manifest and graph files you reviewed. Provide exactly the model IDs selected
during the original run. No model checker runs during the audit.

```sh
python -m scout campaign examples/requirements/campaign.json \
  --model drain --model stalled --backend portable --coverage -o ledger.json
python -m scout campaign-audit examples/requirements/campaign.json ledger.json \
  --model drain --model stalled -o audit.json
```

This example reports four cells, three verified claims and one violation.
The audit replays the violation and six additional traces from coverage probes.
A successful audit means the evidence passed consistency checks. The violation
still needs review. To gate on unresolved claims, use the campaign command's
`--fail-on-review` option.

## What gets checked

1. Scout reopens the manifest and approved inputs, checks the model digests,
   validates the graphs and requires one result per selected model and claim.
   Importing an `sr-evidence/1` recording still uses the Frontends validator.
2. Scout reconstructs the requirement and its fairness assumptions. It compares
   the digests, statements, references, declared bounds, revisions, graph sizes,
   termination rules, trigger counts and adequacy labels.
3. Every [counterexample](witness.md) must replay, falsify its claim and match
   the recorded annotations. Recovery counts are recomputed over the graph.
   For coverage runs, Scout regenerates the stronger claims, binds each recorded
   result to its occurrence and checks the probe summaries. It also checks
   any portable cross-checks for consistency with primary verdicts and replays
   their violations.
4. Scout recomputes model comparisons and the review queue. Omitting `-o`
   prints a JSON summary with the manifest and ledger digests and separate
   replay counts for primary, coverage and cross-check evidence.

## Trust and compatibility

Treat the reviewed manifest and graph files as inputs you trust independently.
A digest identifies content. It cannot establish who generated the ledger, which
executable ran or which limits it used. Recheck positive verdicts by running
the campaign again. Review whether the harness represents the implementation.

Older native ledgers may lack the inline formula, fairness terms and annotated
trace on every cell. The audit then checks the requirement digest and replays
the raw counterexamples against the reviewed manifest. It reports
`legacy: true`. Because the original schema has no signed inventory of fields,
removing all optional evidence across the ledger may be indistinguishable from
an older run or a run without probes. Compare the ledger digest with a trusted
copy if you require exact preservation of a previous run.
