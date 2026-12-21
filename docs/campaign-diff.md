# Gate a revision on the requirements that still apply

Run two approved campaigns with stable component, model and requirement IDs.
Keep the baseline ledger alongside its original evidence. Review the proposed
revision and update its model digest before generating the candidate ledger.

```sh
property-scout campaign-diff baseline.json candidate.json \
  -o changes.json --fail-on-review
```

The default command writes a comparison and returns 0 on success. With
`--fail-on-review`, exit 1 means the comparison was written and needs review.
Exit 2 indicates invalid input or an execution error. Preserve the comparison
as a CI artifact on exit 1. In particular, inspect **review_queue**, which
lists each reason and a recommended action. A row can need several actions.

## Reading the comparison

Each row in `changes` pairs a model ID with a requirement ID. It retains a
primary change label for existing consumers and records both verdicts,
adequacy, trigger counts, coverage status, evidence issues and review reasons.
The queue is recomputed from the cells of both ledgers. An empty or out-of-date
summary in a ledger cannot suppress an unresolved verdict.

| Evidence | Review decision |
|---|---|
| Baseline verified and triggered, candidate violated under matched conditions | `new-violation`. Replay the counterexample. |
| Baseline verified without confirmed exposure, candidate violated | `new-violation-baseline-exposure-unconfirmed`. Check the original trigger as well. |
| Changed bounds, termination mode, requirement, relevant checker, independent checker or limits | Review and establish a matched baseline. A candidate violation also gets a replay action. |
| Model or requirement missing from the candidate | Review each removed pair. Newly added verified pairs can pass. |
| Candidate violated or inconclusive, including persistent issues | Review even if the primary label says `unchanged`. |
| Trigger lost, unexercised or unchecked under fairness | Verify the intended exposure. A positive count decreasing to a smaller positive count alone does not block. |
| Vacuous, inconclusive or dropped coverage probes, or inconclusive independent check | Review the probes or rerun with comparable checks. |
| Missing digests, contradictory verdict fields, conflicting answers to a matched query on the same graph | Regenerate or reconcile the evidence before drawing conclusions. |
| Changed graph or producer revision alone, same clean verdict | Inspect the recorded change. No automatic block. |

Adding recovery checks leaves unrelated LTL comparisons intact. The comparison
uses the checker digest for each query kind and accepts the legacy single-engine
LTL ledger. Legacy reports without sufficient provenance require review.
Removed rows are distinguished from a partial result matrix. Within each
ledger all selected models must have the same requirement set and consistent
model metadata. Invalid IDs, duplicate pairs, malformed limits, unsupported
verdicts, partial matrices and mismatched components are errors.

This is a comparison of trusted local reports. It does not re-run the checker,
authenticate digests, establish model equivalence or test fidelity to source.
Treat the primary label as a description of the recorded transition. Resolve
any evidence issues before attributing a regression to the implementation.
