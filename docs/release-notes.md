Property Scout 2.1.0 adds optional branching and client-history checks to the resumable 2.0 workflow.

- Run `branch` to ask whether recovery remains possible from every reachable state. Use `branch-diff` to replay the same formulas on a revised graph.
- Use `check-history` with an explicit event mapping to check bounded register, session and transaction histories. The existing `history DATABASE` command still lists retained campaign runs.
- Export richer fault models from compatible Go Raft and Rust prepare/vote sources with `fault-graph`. Audit a proposed state partition with `quotient`.

The portable wheel still requires only Python 3.11+. The extended native checks need Stateright Frontends v0.4.0. Finish active native batches with the original binaries before upgrading. See the [upgrade guide](https://github.com/ANRGUSC/property-scout/blob/v2.1.0/docs/maintenance.md) and [worked example](https://github.com/ANRGUSC/property-scout/blob/v2.1.0/docs/extended.md).

In controlled examples, branching distinguished two pairs with identical visible traces. The history checker distinguished all nine changed histories and accepted all nine legal renamings. Adding branching left the original 16-case benchmark at 9 cases distinguished. These examples measure finite model behavior. A discovered hypothesis still needs review before anyone treats it as a requirement.

The attached JSON contains the 2.1 replay. The HTML report covers the earlier 2.0 interruption benchmark. See [evidence and limitations](https://github.com/ANRGUSC/property-scout/blob/v2.1.0/docs/release.md).
