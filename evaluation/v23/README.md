# What can Scout infer from a working implementation?

A queue of capacity one becomes full after every successful put. That
observation can look like a requirement until you try capacity two.
Scout suggested it from the first graph. The second graph refuted it on
428 of 792 successful puts. A more useful requirement, that each put
creates unfinished work, was absent from the first ten suggestions.

Across five bounded studies, **13 of 30 independent requirements** appeared
in the first ten suggestions per case. The agents entered the remaining 17
by hand. All 30 held with exercised triggers in both configurations.
The [design](PROTOCOL.md), [reference list](reference.json),
[ranked observations](results.json), [individual reviews](review.json)
and [timed answers](trials.json) are available for audit.

| Implementation and change | Prefixes per arm | Reference hits / 6 | Additional | Incidental | Transferred / 10 | Manual s | Assisted s |
|---|---:|---:|---:|---:|---:|---:|---:|
| SQLite, enclosing BEGIN | 2,801 | 3 | 4 | 3 | 7 | 4.245 | 3.098 |
| asyncio.Queue, capacity 1 to 2 | 3,280 | 4 | 4 | 2 | 8 | 4.022 | 2.610 |
| AnyIO memory streams, capacity 1 to 2 | 3,351 | 1 | 3 | 6 | 8 | 3.859 | 3.452 |
| h11, pipelined second request | 1,094 | 2 | 5 | 3 | 10 | 3.732 | 3.763 |
| websockets, server to client | 567 | 3 | 4 | 3 | 9 | 4.309 | 3.003 |

## Interpreting the results

A dedicated agent developed the [miner](../../docs/induction.md) without
seeing the cases. Another agent read the adapters and wrote six obligations
per API before seeing predictions. This measures discovery given an engineered
vocabulary and a narrow guard/effect language. The evaluator knew the
scenarios and chose the reference subset. This was a single AI judgment,
without independent human review or a comparison to the previous miner.

Exact reference precision at ten was **26%** (13/50) and recall was **43.3%**
(13/30). The evaluator marked 20 other suggestions potentially useful,
including weaker conditions, and 17 incidental. Of 42 that survived transfer,
nine were still incidental. A second passing configuration cannot establish
intent. For each suggestion, its position in `offers` corresponds to the same
position in the review and both observations. Integer decisions identify
one-based references. The scoring command lists missed reference numbers.

- **SQLite** captured rollback of the first insert. Releasing the outer
  savepoint ended the default transaction but left an explicit BEGIN active.
- **Queue** captured the condition for excess task completion. It missed
  the guarantee that removing an item frees capacity.
- **AnyIO** identified the full-buffer precondition for a blocked send.
  Four close guards reflected the driver's once-per-handle rule. Scout
  missed both end-of-stream conditions about senders and buffered data.
- **h11** recovered that a successful reset restores the peer to idle.
  It missed both completion requirements for reuse, even though every
  suggestion transferred.
- **WebSocket** recovered closure on EOF. The assumption that outgoing EOF
  requires no previously received Close failed for the client role.

See [storage and queue bounds](storage.md) and [protocol bounds](protocols.md).
These are 22,186 history prefixes including roots, with shared prefixes and
scripted clients. They are neither independent samples nor full application
workloads. The eight failed transfers are counterexamples to extrapolation.
No library defect is claimed. Direct endpoint checks, portable LTL and native
Stateright agreed on 134 distinct graph/formula checks after deduplication
within each graph. Both checker witnesses were replayed for each failure.

## How much editing did selection save?

Two adapter authors translated six English tasks per packet to
`[step, phase, atom, boolean]`, with phase `pre` or `next`. Each saw
a case once. The assisted packet also offered ten numbered suggestions
to inspect. Selecting one required its one-based index. All other entries
were written in full. Both arms exactly matched all 30 frozen tuples.
The 13 selections saved 13 full entries, with 50 suggestions to inspect.

Both workers proceeded in the order SQLite, h11, queue, WebSocket, stream.
A (storage author) alternated starting manual. B (protocol author) started
assisted. **The manual worker had built the adapter in every pair.** This
confounds familiarity with assignment. There was one pair per case, no
randomization and no separate human timing. The generic SQLite rollback
task was interpreted as the outer rollback by both workers.

Summed elapsed times from packet read through file write, including tool
latency, were **20.166 s manual and 15.926 s assisted**. Ranking on already
captured graphs took another 0.093 s (SQLite 19.12, queue 32.10, stream
29.95, h11 7.78 and WebSocket 3.66 milliseconds). Including that charge,
the observed reduction was **4.15 s, or 20.6%**, across these small tasks.
HTTP was slightly slower. The figures exclude common packet preparation,
capture, validation and study setup. The authors spent 93 and 125 elapsed
seconds on the two adapter groups in parallel. Reference design took 23 s
and separate evaluation 19 s. The study does not establish total engineering
or human time saved. A larger blinded trial should randomize familiarity
and include the cost of creating observables.

## Reproduce

From the checkout, audit the frozen scores with Python 3.11+ and no extras.

```sh
python -m evaluation.v23.score
```

The original environment was Linux CPython 3.12.16 with SQLite 3.55.0.
For live captures use a fresh environment with the optional study packages.

```sh
python -m pip install anyio==4.14.2 h11==0.16.0 websockets==16.0
python -m unittest evaluation.v23.test_capture evaluation.v23.test_storage evaluation.v23.test_protocols
python -m evaluation.v23.study --verify
python -m evaluation.v23.packets fresh-packets
```

For the second checker, configure [native tools](../../docs/projects.md)
as in the [campaign workflow](../../.github/workflows/campaign.yml) and run
`python -m evaluation.v23.study --native --verify`. Both verification modes
compare the graph hashes, rankings, supports, misses and recorded portable
paths. The packet command regenerates inputs and times ranking. New authoring
sessions are needed to collect new elapsed times.
