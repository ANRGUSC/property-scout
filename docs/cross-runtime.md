# Check the cache contract across Python and Node.js

Run this optional example from the repository root with Python 3.11+ and
Node.js 18+ on the path. It uses only their standard libraries.

```sh
python -m examples.lru_cache.cross_runtime > cache-comparison.json
```

The command starts a fresh Node process with a 15-second timeout. The
JavaScript program builds its own input tree and replays every prefix on
a fresh two-entry `Map`. On a hit, LRU deletes and reinserts the entry.
FIFO leaves the insertion order unchanged. A separate observer ranks keys
by the position of their latest read since clear. Node receives no Python
graphs, paths or expected results.

Python independently generates both `OrderedDict` history receipts. It
checks graph coverage and recomputes the contract from each path using
a list of the last two distinct reads. The comparison then matches each
Node record to the Python record, including the path, eligible actions,
ordered keys, reference ages, event payload and state and step facts.

The four inputs are clear and reads of A, B and C. Depth five gives
1,365 prefixes per policy including the empty history. A useful spot
check is A, B, A, C. Both observers expect B to be evicted. Both LRU
wrappers evict B and both FIFO controls evict A. A passing comparison
therefore includes the intended FIFO violation.

Success prints one JSON report with runtime versions, example source
digests, per-policy observation and receipt digests, and a canonical
SHA-256 digest of the report excluding its own `sha256` field. A missing
runtime, timeout, incomplete history or disagreement exits nonzero.
Run the Node probe alone to inspect its observations.

```sh
node examples/lru_cache/map_probe.mjs > map-histories.json
python -m unittest discover -s tests -p 'test_cross_runtime.py' -v
```

Agreement applies to these serial wrappers and this workload through
five actions. Longer histories, other capacities, concurrency and general
library behavior remain outside scope. This experiment leaves project
reviews and qualification unchanged.
