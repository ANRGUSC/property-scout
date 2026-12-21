# Bounded checks in a persistent project

Add `--checks checks.json` to a project run to retain explicit branching-time
and client-history observations alongside its requirements evidence. The checks
use graphs already frozen in the selected project revision and run twice before
the same SQLite transaction records the run. Existing schema 1 databases open
directly, and v2.1 runs retain their original payloads.

## Check a frozen queue model

Set up Frontends v0.4.0 and the native tools as described in the
[native setup](../README.md#native-setup). Create a new project database.

```sh
property-scout init queue.db examples/requirements/campaign.json --model drain --model stalled
```

Save this as `checks.json`. Each check ID must be unique within the file.
Each check names a model included in the run selection.

```json
{
  "schema": "scout-project-checks/1",
  "checks": [
    {
      "id": "drain-can-empty",
      "model": "drain",
      "kind": "ctlstar",
      "formula": ["forall", ["always", ["exists", ["eventually", "empty"]]]]
    },
    {
      "id": "stalled-can-empty",
      "model": "stalled",
      "kind": "recover",
      "formula": "empty"
    }
  ]
}
```

```sh
property-scout run queue.db --model drain --model stalled --checks checks.json
property-scout export queue.db --run-id 1 -o queue-run.json
property-scout report queue.db --run-id 1 -o queue-review.html
property-scout doctor queue.db
```

The drain model records `observed-pass`. The stalled model records
`violation-observed`, with a replayed prefix to a state from which the queue
cannot empty. `recover` means AG EF over one state observable and compares
the native result with independent reverse reachability. `ctlstar` supports
state atoms, Boolean operators `not`, `and`, `or`, `implies`, path quantifiers
`exists` and `forall`, and temporal operators `always`, `eventually`, `next`,
`until` and `weak_until` inside quantified paths. Both use the configured
Stateright-TL engine and the graph's completion mode without fairness.
A general CTL* violation identifies a failing initial state.
`--product-limit` sets the native product-node budget, and `--seconds` sets
a wall-clock limit per invocation.

## Add a client-history check

The following is one entry in the `checks` array. It applies to a selected
model named `register` whose graph uses the two listed action labels. Map each
graph action explicitly, using `null` for omitted events. Use graphs that
preserve the original action identities and path multiplicity.

```json
{
  "id": "register-reads",
  "model": "register",
  "kind": "history",
  "max_depth": 64,
  "max_paths": 1000,
  "mapping": {
    "kind": "register",
    "initial": 0,
    "actions": {
      "call": {"invoke": 1, "op": "read"},
      "return": {"return": 1, "value": 0}
    }
  }
}
```

The exporter walks original graph actions up to the specified depth and path
bounds. It sends each nonempty completed history to `stateright-history`.
The run retains each emitted path's original start, action slots, projection,
and checker verdict. The counters also cover pending and empty paths.
`SCOUT_HISTORY` selects the checker executable, and `--seconds` caps each
complete history attempt including enumeration. See
[explicit client histories](extended.md#explicit-client-histories) for details
and for session and transaction mappings.

## Read the results

| Status | Meaning |
| --- | --- |
| `observed-pass` | Both bounded checks agree on a positive observation with nonconstant branching observables or complete, nonempty history coverage. |
| `violation-observed` | At least one attempt produced a violation. Coverage gaps or repeat disagreement appear in the reasons. |
| `incomplete` | A limit, missing exercise, checker abstention or repeat disagreement prevents a positive observation. |

Every supplemental row remains pending human review. A constant branching
observable, a history cutoff, an empty or pending history, and a checker
abstention block an `observed-pass`. The branching exposure counts describe
each named observable across reachable states. Reviewing combinations of
guards requires separate evidence. Invalid input, checker failure, or changed
tool identity aborts the run before commit. A wall-clock limit can leave an
incomplete observation. With `--fail-on-review`, the run is retained and
pending review returns exit 1. Requirements retain their existing gate and
review workflow. Supplemental comparisons, batch scheduling, and qualification
are separate work.

The exported run includes the exact request, both observations, limits and
SHA-256 fingerprints linking the result to the specification, manifest,
model evidence, normalized graph, and tools. These fingerprints support
integrity checks and carry no signature or reviewer identity. `doctor`
validates the links, branching exposure and witnesses, and history action
slots against the retained graphs. `history` shows summaries, and `report`
renders the results for review. Keep exported JSON and the database private
if client operations contain sensitive observations.
