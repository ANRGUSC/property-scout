# Test one contract against a behavior control

A good control changes behavior that matters to the contract. For example,
a cache with a capacity of two reads **A, B, A, C**. An LRU cache refreshes A
on the third read and evicts B. FIFO leaves A first in line and evicts A.
The same capacity claim holds in both models. Only a contract that can
distinguish these behaviors makes a useful test of the policy.

## Run the example

From a checkout, use fresh paths. For dual checking, configure the
[native engines and Frontends](projects.md) first. The cache includes an
LTL contract and a recovery contract, so both native engines are needed.

```sh
python -m examples.lru_cache.build cache-models
python -m examples.lru_cache.fidelity cache-histories
python -m scout init cache.db cache-models/campaign.json --model lru --model fifo
python -m scout run cache.db --backend dual --model lru --model fifo
python -m scout assure cache.db --run-id 1 --model lru --control fifo \
  --requirement eviction --fidelity cache-histories/lru.json \
  --control-fidelity cache-histories/fifo.json --fail-on-review -o eviction.json
```

With the two checkers and full depth-five receipts, this gives a mechanical
`pass`. Each receipt covers 1,365 input prefixes including the empty history.
The LRU graph has 10 states and 40 edges. FIFO has 22 states and 88 edges.
Look at `observed_difference.path` and `observed_difference.changes.event` for
the first differing victims. This comparison uses common input histories
and checks events, enabled actions, state atoms and step atoms. It excludes
the private state keys. A missing difference is reported as `null`. This
diagnostic alone cannot establish that a control is relevant.

Try `--requirement capacity` with a new output filename. Both models meet
that requirement, so the flip fails. With a portable-only run, the
eviction flip still succeeds but backend agreement remains unknown.

## Review a queue without native tools

```sh
python -m scout init queue.db examples/requirements/campaign.json --model drain --model stalled
python -m scout run queue.db --model drain
python -m scout run queue.db --model stalled
python -m scout assure queue.db --run-id 1 --model drain --control-run-id 2 \
  --control stalled --requirement drains-after-stop -o drain.json
```

In `drain.json`, `flip` is `pass`. The overall status is `unknown` because
the queue example has no history receipts or second engine. Check
`control.triggered_violation.trace` for a stop followed by a repeating
nonempty queue. Changing the requirement to `never-reopens` gives a failed
flip even though a different requirement was violated.

## Interpret the evidence

- The two models must have distinct graphs and share one stored snapshot
  version, claim, bounds, machine, representation, termination mode,
  observable types, checker identities and limits. The revision and
  configuration can vary. The control defaults to the baseline run.
- Scout reloads both attempts in each named run, audits all cells, replays
  recorded violations and checks the stored gate assessments and repeat
  comparison. A fresh portable check of the selected contract is capped by
  the recorded limits, 100,000 product nodes and 90 seconds per query.
  A flip requires `Verified` on the baseline and `Violated` on the control
  in both attempts and in the fresh check.
- Scout searches for a fair execution exercising each trigger by refuting
  `G !trigger`. Without a trigger it seeks any fair execution. For triggered
  LTL controls it also refutes `claim OR G !trigger`, keeping the violation
  and the trigger on one execution under the original fairness terms.
  For a triggered recovery control the recorded path to a trap must itself
  exercise the trigger. Otherwise this check stays unknown.
- Each receipt must match its graph digest and cover every state and edge
  without a mismatch. Histories extend only through the measured depth.
  The receipt cannot authenticate the producer or prove the state key retains
  all relevant information on longer histories.
- `status` combines the flip, history checks, witnesses and the five mechanical
  [gates](gates.md) on both models. A failed check dominates unknown.
  Missing evidence, an inconclusive recheck or a lone backend can leave
  the assessment unknown. The report preserves the snapshot version and
  digests. A historical assessment applies only to that snapshot.

A mechanical pass leaves the database and all human decisions unchanged.
Review source fidelity, control relevance, and assumptions separately.
The JSON schema is `scout-assurance/1`. Output goes to stdout by default.
`-o` requires a new file. With `--fail-on-review`, a nonpassing mechanical
status exits 1 after writing the report. Invalid evidence or an I/O error
exits 2.
