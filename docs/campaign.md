# Requirements-first verification campaigns

Use this workflow when you know which component and requirements to verify.
It separates the component scope, alternative finite models, and properties
you actually intend to check. It does not discover targets, execute imported
code, or scan projects on its own. Prior exploratory commands remain separate.

## Installation and test run

Install the Scout package in Python 3.11+. Install the Stateright Frontends
engine and use the matching Frontends checkout for its independent evidence
validator. The first example uses Frontends 0.3.0. Set SR_HOME to the checkout
and put stateright-engine on PATH, or point SCOUT_ENGINE to the exact binary.
Verify release checksums or compile from a reviewed, pinned source revision.
See the [queue walkthrough](../examples/requirements/README.md).

## Manifest and result

- Name one human-reviewed component, with explicit scope and preconditions.
- Select each approved local model by ID. Declare the producer revision, bounds,
  and canonical JSON digest (scout.adapters.fingerprint). A digest identifies
  evidence, not its fidelity. Use a scout/1 graph or sr-evidence/1 recording.
- Assign stable requirement IDs, source references and plain statements. Supply
  an LTL JSON syntax tree with atoms and optional trigger and step fairness.
- A successful launch does not imply a passing campaign. The report prioritizes
  counterexamples, inconclusive verdicts, and missing exposure. Matching
  declared bounds and verdicts does not establish model equivalence.

A reachable trigger appears somewhere in the graph. It does not establish
exercise on a fair execution or rule out all vacuity. Fair queries explicitly
flag that limitation. Review states, transitions, snapshots and scheduler
assumptions independently. Replay discrepancies against executable models
before attributing them to source behavior. Do not publish private traces.

For a conservative CI gate, pass **--fail-on-review**. Exit 0 means no
review-queue rows, exit 1 means the report was written but needs review, and
exit 2 means invalid inputs or execution error. Make sure CI retains the report
even on exit 1. The report records the selected engine's SHA-256 in addition to
the exact manifest and model digests.

### Review two revisions

Run the same campaign with separately approved model evidence for two revisions.
Then pass the two result JSON files to **property-scout campaign-diff** in
baseline/candidate order with **-o changes.json**. This keeps a changed claim,
runtime, bounds or termination mode separate from a newly violated stable claim.
A new violation with an unexercised baseline trigger is labeled accordingly.
The comparison does not establish equivalence or authenticate external reports.

For **AG EF** recoverability, set kind to **recover** and formula to a single
state atom. This asks whether every reachable state has a path back to a
goal. This mode uses the original Stateright engine (set SCOUT_UPSTREAM or PATH). Scout cross-checks its verdict with independent reverse
reachability and reports the number of states that cannot reach the goal.
This is not a promise that every execution recovers. Fairness is not accepted
for this mode; the timeout is imposed separately for each query kind.
