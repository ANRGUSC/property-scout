# Bounded LRU cache example

## Cache contract

A serial cache starts empty, stores two keys and accepts reads of A, B or C
and an unconditional clear. Each read refreshes the key. A miss at capacity
evicts the least recently read resident. The cache must contain the last two
distinct keys read since the most recent clear, or all of them if fewer.
A clear immediately empties it. From any reachable state some action sequence
can return to empty.

The implementation uses Python's `collections.OrderedDict`, with the
oldest entry first. The reference implementation of the contract assigns
each key an age equal to the number of other distinct keys read since it.
It evicts at age two. The snapshot contains the full ordered list of keys
(values equal keys) and all reference ages. The choice to refresh on reads
is constant within each model.

The **FIFO** control deliberately skips refresh. Read A, B, A, C. A is
newer than B after the third read, so the fourth read must evict B. FIFO
evicts A. This policy difference violates the LRU contract by construction.
Both policies still satisfy capacity, immediate clear and recoverability.

## Reproduce from the project root

With Python 3.11+ use a fresh output directory. Inspect the generated
manifest and the separate local state snapshots before selecting models.

```bash
python -m examples.lru_cache.build scout-run/cache
python -m scout campaign scout-run/cache/campaign.json --model lru --model fifo \
  --backend portable -o scout-run/cache/result.json --html scout-run/cache/report.html
python -m examples.lru_cache.replay scout-run/cache/result.json
```

The replay command checks all ten expected verdicts, matches the graph
and requirement digests to a fresh build and executes each FIFO witness
prefix and two full loop iterations on a new instance. It prints the
observed and expected victims and memberships at the first mismatch.
Different checkers can choose different failing paths.

An installed CLI can also check the generated manifest outside this checkout.
Omit `--backend portable` for the native checkers with the Frontends prerequisites.
The two deliberate violations should enter the review queue. Expect 10 states
and 40 edges for LRU, 22 states and 88 edges for FIFO. The age observer can
disagree with FIFO, which is why the second graph has more states.

The model has no concurrency, expirations, exceptions, external writes or
variable values. The experiment checks a specific wrapper and a bounded
workload. It establishes no general property of Python's cache implementations.
