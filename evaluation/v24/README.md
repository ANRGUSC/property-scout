# Does a second training configuration help?

The two-graph miner transferred three more suggestions and recovered two
fewer reference obligations. Use it when stability matters. Keep the
single-graph search available for finding alternatives.

| Metric | 2.3 on A | 2.4 on A and B | Goal |
|---|---:|---:|---:|
| Reference recall | 51/60 (85%) | 49/60 (81.7%) | 80% |
| Reference precision | 51/98 (52.0%) | 49/98 (50%) | 60% |
| Transfer to C | 93/98 (94.9%) | 96/98 (98.0%) | 95% |

An independent AI evaluator wrote the [ten cases](cases.md) and
[60 references](reference.json) without inspecting the discovery code
or predictions. All 180 reference checks were exercised and passed.
There were 9,939 bounded history prefixes across 30 local configurations.
Both methods left two slots empty in ElementTree. The new method recovered
two more references across dependency scheduling and heap operations,
but lost four across configuration parsing, counting and filesystem
operations. Both failed transfers in the new method occurred in decimal
arithmetic. No inconclusive or absent trigger was counted as a success.
These are exact matches to a small reference subset. Additional useful
suggestions may exist. The [protocol](PROTOCOL.md) changes both ranking
and available evidence. These cases differ from the previous five, so
compare the two columns here rather than comparing across datasets.

## Randomized editing pilot

Two AI workers translated the same English tasks into structured
obligations. A balanced random assignment gave each worker five cases
with suggestions and five without. Both worked in sorted case order.
Neither had written the adapters, though one had developed the new miner.
Each worker saw only one packet per case. A selection used a one-based
index, with missing entries written in full. Each packet clock ran from
the read through the answer write and includes tool latency.

Both arms produced 60/60 correct answers. Assisted editing used 49 selections
and 11 full entries. Summed manual time was 26.935 seconds. Assisted time
was 20.432 seconds plus 0.023 seconds for ranking on existing graphs.
The **24.1% reduction** missed the 50% goal. One trial per case with
two AI workers cannot estimate human savings. Graph design, capture,
validation, study setup and independent reference creation were excluded.
The 98 suggestions were available for inspection. Attention per suggestion
was not measured.

## Reproduce

From the checkout with Python 3.12, run

```sh
python -m evaluation.v24.measure --verify
python -m evaluation.v24.score
python -m evaluation.v24.measure --packets fresh-directory
```

The first command compares fresh graph digests, suggestions, held-out
portable verdicts and reference checks to [recorded results](results.json).
Endpoint scans cross-check the checker and each reported violation is
replayed. The second audits [timings and answers](trials.json).
The third prepares new task packets. New sessions are needed for new times.
The comparison covers only immediate guards and effects. Delayed responses,
source extraction and resumable exploration have separate regression tests.
