# Reviewing bounded results through eight gates

A workspace preserves the checker result in `raw_status` and records the
reviewed assessment in `status`. A raw `Verified` or `Violated` survives
only when all eight gates pass. Any failure or unknown leaves the assessment
`Inconclusive`. **Inspect raw violations first**, including any whose review
is incomplete. Both the raw result and annotated counterexample remain
available. A reviewed violation still concerns the supplied finite model.

| Gate | Evidence required to pass |
|---|---|
| `fidelity` | A human reviewed the model, state keys, observations and implementation correspondence. |
| `determinism` | The workspace observed matching results on a second bounded run. |
| `reachability` | Audit confirmed a nonempty reachable graph and, if declared, an exercised trigger. A trigger with unchecked fair-path exposure remains unknown. |
| `non_vacuity` | Each single-occurrence strengthening of a verified LTL claim has an audited counterexample. See exceptions below. |
| `negative_control` | A human reviewed a deliberate control and its observed failure for the intended reason. |
| `backend_agreement` | Native and portable checkers with distinct recorded identities reached the same conclusive outcome. |
| `reproducibility` | Evidence metadata is consistent and the audit of approved inputs and recorded witnesses succeeded. |
| `assumptions` | A human reviewed the disclosure of bounds, environment, fairness and omitted behavior. |

For a refuted claim, an audited counterexample demonstrates the failure
directly. For verified recovery, an audited independent reverse search must
find zero traps. The single goal in **AG EF goal** is essential because
replacing it with false leaves every state in a nonempty graph unable to
reach the goal. This check permits a zero-step recovery. It does not imply
that every execution eventually visits the goal.

A portable-only run cannot establish agreement. For a full review, run native
checks with portable cross-checking and occurrence coverage. Repeating a
check on frozen graph evidence does not establish that the original source
or harness is deterministic.

## Human review file

Supply `--reviews reviews.json` when running the workspace. The file is a
JSON array. Start with `[]` when no review has occurred. Here is a template
for one pending decision. Replace the digest placeholders with the exact
64-character lowercase hex strings from the reviewed ledger. Enter the
reviewer's name, decision and actual observations for each category.

```json
[
  {
    "model": "drain",
    "requirement": "drains-after-stop",
    "manifest_sha256": "<ledger manifest_sha256>",
    "evidence_sha256": "<cell evidence_sha256>",
    "requirement_sha256": "<cell requirement_sha256>",
    "reviewer": "<reviewer>",
    "fidelity": {
      "decision": "reject",
      "evidence": "The transition mapping has not been reviewed."
    },
    "negative_control": {
      "decision": "reject",
      "evidence": "The stalled control has not been replayed."
    },
    "assumptions": {
      "decision": "reject",
      "evidence": "The scheduling assumptions still need review."
    }
  }
]
```

Each decision must be `accept` or `reject` with a nonempty note or reference.
For example, review the stalled queue's trace for an observed stop followed
by a nonempty cycle, then record the matching control ledger and relevant
steps. Another failed requirement alone cannot establish this control.

The manifest digest binds the scope, bounds, revision and other declared
inputs. Missing reviews and mismatched digests leave all human gates unknown.
Any manifest edit requires a fresh review. One file can cover the entire
manifest while a run selects fewer models. All entries are validated, then
only selected pairs are used. Duplicate pairs and malformed entries are errors.

The names, notes and decisions are trusted human assertions. Scout does not
authenticate reviewers, follow evidence references or certify the accuracy
of those assertions. Protect the review file and review changes separately
from generated evidence. Callers of `scout.gates.assess` must supply actual
rerun and audit results as booleans. These values cannot be set by a review
entry.

The persistent non-vacuity gate also checks for simple syntactic redundancies
in verified formulas. Inspect self-implications, repeated conjuncts or disjuncts,
and complementary Boolean operands even when every individual occurrence
was sensitive. These local checks cannot establish general logical independence.
