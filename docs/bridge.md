# Reuse a recorded scenario in a requirements campaign

`property-scout stage` converts selected outputs of `analyze` into explicit
campaign inputs. It reads local data only. It never searches for source,
compiles a program, runs a driver or borrows a mined requirement.

## Example

Suppose `run/default/` contains a Rust reducer recording whose `Add` action
sets a Boolean field called `full`. Put the following in `recipe.json` beside
the `run` directory. Replace the labels, revision, bounds, requirement and
reference with those reviewed for your application.

```json
{
  "schema": "scout-stage/1",
  "component": "single-slot buffer",
  "models": [
    {
      "id": "buffer",
      "scenario": "run/default",
      "revision": "buffer-v1",
      "bounds": "one slot, serial Add and Take calls from Default",
      "machine": "buffer",
      "representation": "compiled Rust reducer",
      "configuration": "default"
    }
  ],
  "requirements": [
    {
      "id": "after-add",
      "reference": "buffer-spec.md#successful-add",
      "statement": "After an enabled Add the buffer is full.",
      "trigger": "do Add",
      "formula": ["always", ["implies", "do Add", ["next", "full=true"]]]
    }
  ]
}
```

```bash
property-scout stage recipe.json -o staged
property-scout campaign staged/campaign.json --backend portable --model buffer -o result.json
```

Inspect `staged/campaign.json`, `staged/models/buffer.json` and
`staged/provenance.json` before approving the model in the second command.
The requirement reference remains a label. Keep the reviewed specification
available separately. Include more models in the recipe to apply the same
requirements to other scenarios. Every observation must exist on every model.

## Required artifacts and checks

Each scenario directory under the recipe directory must contain all four files.

- `driver.json` must identify a supported API and scenario and report a
  repeatable run with a recorded source digest.
- `driver.rs` for reducer or prepare-vote, or `driver.go` for RawNode,
  must match the byte digest in the metadata.
- `snapshots.txt` supplies the recorded Rust states and edges or Go schedules.
- `graph.json.gz` must be a valid scout/1 packet and match the projection
  reconstructed from those snapshots, including transition order and atoms.

For a reducer comparison that froze the baseline projection, add
`"state_schema": ["full=true", "value=7"]` to that model, substituting the
exact reviewed baseline state atom names. Otherwise the ordinary reducer
projection uses only nondefault observations. A mismatch fails staging.
An explicit projection can hide unselected values. Review its adequacy.

The output directory must be new. The bridge validates the entire candidate
campaign before publishing it. Input files and the expanded graph are each
limited to 64 MiB. Only graph packets, a manifest and provenance digests
are copied into the campaign. Keep the original recordings for independent
review. Source digests and repeatability are reported by the producer.
Matching a local driver digest and reconstructing the graph cannot establish
which source was compiled, that the driver produced the snapshots, or that
the supplied finite environment represents all relevant executions.
