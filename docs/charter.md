# Measure coverage against an independent charter

A campaign can exhaust every approved graph and still omit an entire representation.
A charter lists the checks a reviewer intends to see, including checks that have no
model yet. Author it from the component contract and design before inspecting results.
Review it separately from changes to the harness.

## Find the missing queue checks

From the repository root, choose a new database path and use the
[queue contract](../examples/requirements/README.md#queue-contract) and its
[example charter](../examples/requirements/charter.json).

```sh
python -m scout init queue.db examples/requirements/campaign.json --model drain --model stalled
python -m scout run queue.db --budget 2
python -m scout charter queue.db examples/requirements/charter.json -o queue-coverage.json
```

The manifest covers two worker behaviors and two requirements on explicit graphs.
The charter also asks for the same two requirements on a replay of the draining
worker's API. It excludes a multiworker scenario with a recorded reason.

| Measure | Expected | Interpretation |
| --- | ---: | --- |
| In scope | 6 | Four graph checks and two API checks |
| Current | 4 | All four graph checks have matching evidence |
| Missing | 2 | Neither API check has a model |
| Raw verified | 3 | The draining worker passes both checks and the stalled worker stays stopped |
| Raw violated | 1 | The stalled control fails to drain |
| Satisfied | 0 | The portable run still needs independent checking and human review |

Inspect the two entries with `model: null`. Each `proposed_comparison` points to a
run on the draining graph and changes only the representation label. To pursue
one, hold capacity, worker count, scheduler, trigger and requirement fixed. Build
and review the corresponding [API harness](explore.md), compare its observations
with the graph, and explain any divergence. Give the new model a distinct ID.
Approve it through [project expansion](projects.md) and update both mappings.
Run again and review the new evidence. Scout never runs the proposed change on
its own. A one-label difference alone cannot establish equivalent behavior.

## Author an inventory

Use JSON with schema `scout-charter/1`, the campaign's exact `component`, a nonempty
`reference` identifying the scope authority, and a nonempty `targets` array.
The reference is recorded as text. Scout does not fetch it.

```json
{
  "schema": "scout-charter/1",
  "component": "bounded queue example",
  "reference": "README.md#queue-contract",
  "targets": [
    {
      "machine": "queue",
      "representation": "explicit graph",
      "configuration": "drain",
      "model": "drain",
      "requirement": "drains-after-stop",
      "requirement_sha256": "3604c9c6b228bbed885ac639a77c2e2fd9876177338496ea6bec855a867f37fa",
      "in_scope": true
    }
  ]
}
```

- Each distinct machine, representation, configuration and requirement tuple is
  one target. List applicable tuples explicitly. Scout never multiplies unrelated
  labels together. Use exact names without surrounding whitespace.
- A machine, representation and configuration together identify a single model.
  Give each distinct scenario its own configuration label. Use `model: null` for
  unmapped work, or a planned model ID for missing evidence. Use the same mapping
  across requirements. Manifest labels must agree where supplied. The field
  `labels_from_charter` identifies labels supplied only by the charter.
- Model and requirement IDs follow the [manifest](campaign.md) rules. A missing
  requirement may be listed before its formula has been approved.
- Set `in_scope` to a Boolean. Every exclusion needs a nonempty `reason`.
  Keep at least one target in scope.
- The default `expected` verdict is `Verified`. Use `Violated` with a nonempty
  `reason` for an intentional control selected in advance. The eight evidence
  gates still apply. A control result cannot replace a review of another target.
- Bind each target to the reviewed **whole requirement object** with
  `requirement_sha256`. A target without a pin remains pending. Every pin for a
  given requirement ID must agree. To compute pins after reviewing a manifest,
  run the following from the repository root.

```sh
python - <<'PY'
import json
from pathlib import Path
from scout.adapters import fingerprint

manifest = json.loads(Path("examples/requirements/campaign.json").read_text())
for claim in manifest["requirements"]:
    print(claim["id"], fingerprint(claim))
PY
```

## Interpret the report

`scout.charter.compare(manifest, history, charter)` consumes trusted chronological
project records. The CLI reads one snapshot and adds the project version. The
`scout-charter-assessment/1` report includes totals under `coverage`, per-label
counts under `dimensions`, and individual in-scope `cells` with reasons and actions.

- `current`, `missing` and `stale` partition the intended inventory. A stale result
  has a changed input, mapping or requirement pin. Unmapped and unrun checks
  remain missing. A previous pass never replaces a newer stale observation.
- Raw counts cover current observations. `unexercised` overlaps these counts
  when the declared trigger was never reached. Read the
  [planner reasons](planner.md) for disagreement, vacuity and pending evidence.
- `verified` counts expected passes with matching pins, matching repeats, all
  [eight gates](gates.md) passed and no unresolved reasons. A reviewed expected
  violation contributes to `controls_confirmed`. Their sum is `satisfied`.
  Every other target contributes to `needs_review`.
- `excluded` lists explicit exclusions. `unlisted` shows manifest pairs that do
  not appear in the charter. Review both lists for omissions. Neither contributes
  to the denominator or to the review exit code.

For CI, add `--fail-on-review`. Scout writes the JSON report first and exits 1
if any in-scope target needs review. A normal report exits 0. Invalid input or
an I/O error exits 2. Use a separate regular output file or omit `-o` for stdout.

Keep the reviewed charter and reports under version control. Compare
`scope_sha256` before treating changes in counts as progress. This digest covers
the component, sorted in-scope coordinates, expectations and pins. It stays stable
when a missing model receives a mapping. `charter_sha256` covers the entire charter,
including mappings, target order, references and exclusions. `manifest_sha256`
identifies the project inputs. Digests detect changes and cannot attest to
completeness, reviewer identity, or the fidelity of a model to a deployed system.
