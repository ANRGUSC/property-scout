Property Scout 2.0.0 brings resumable, requirements-first checking to finite models.

- Approve explicit models and bounds. Track missing coverage independently of the models present.
- Pause after a model, transfer a verified SQLite snapshot and resume on the original checker version.
- Replay counterexamples against an implementation, compare a control and keep human qualification separate.
- Install the dependency-free portable wheel offline on Python 3.11+ and run the bundled queue example. Native cross-checks require separately installed Stateright tools.

In three interrupted comparisons against the previous nine-model project transactions, median validated coverage grew 44.4% at equal CPU including full review, with 92.9% fewer duplicate passes. Per-model checkpoints matched the batch at equal pass budgets. During incremental approval of queue capacities, the original script with stable per-model manifests was faster than Scout. These results concern the specified automated workloads.

Read the [installation and upgrade guide](https://github.com/ANRGUSC/property-scout/blob/v2.0.0/docs/maintenance.md) before upgrading an active batch. See [release evidence and limitations](https://github.com/ANRGUSC/property-scout/blob/v2.0.0/docs/release.md) for the scope and the counterexamples. Download the HTML report for offline use.
