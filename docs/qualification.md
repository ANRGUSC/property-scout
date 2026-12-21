# Qualify a bounded model and control

A run can finish with every checker in agreement and still leave a claim
unreviewed. Use `qualify` to combine the pinned scope, latest runs, independent
history measurements and reviewer decisions into a single offline report.

## Rehearse a handoff

From the repository root, choose a fresh directory. The portable version
needs Python 3.11+ only. With the [native checkers](projects.md) configured,
add `--backend dual` to exercise both checkers.

```sh
python -m examples.lru_cache.rehearse cache-run
```

Open **cache-run/index.html**. In both experiments the first three reads
are A, B, A. A request for C forces eviction. LRU retains A, while FIFO
retains B. The independent [list oracle](../examples/lru_cache/oracle.py)
derives the expected contents from each input sequence. It never reads
the implementation's age counters to decide which keys should remain.
The optional [Node Map comparison](cross-runtime.md) checks a separate
implementation on all 2,730 prefixes.

The rehearsal starts from a charter for two policy-sensitive contracts
on two configurations. It reports the missing FIFO model, registers the
expanded manifest, checkpoints LRU and restores the interrupted campaign to
a new database. The resumed worker runs FIFO. It records five contracts
per model for regression testing, including six checks outside the four
chartered targets. The [API replay](../examples/lru_cache/replay.py)
reproduces both control violations. A separate example with an intentionally
incomplete key diverges at the third tick. All review decisions remain open.

To regenerate the decision with new output filenames, run

```sh
cd cache-run
property-scout qualify resumed.db charter.json \
  --charter-sha256 "$(cat charter.sha256)" --receipts receipts \
  -o checked.json --html checked.html
```

Expect exit **1** on this example. The command writes both reports before
returning. Exit **0** requires qualified evidence for the entire in-scope
inventory. Exit **2** indicates invalid inputs or an execution error. A
successful rehearsal itself exits 0 because it tests that review stays open.

## Review a real bounded claim

1. Freeze an independently reviewed [charter](charter.md) before the first
   check. Retain its canonical `charter_sha256` outside the working folder.
   Each in-scope machine, representation and requirement must have one
   baseline and one expected failing configuration. Use separate charters
   for distinct comparisons. Pin the claim and label all three model axes
   explicitly. Declare why the control must fail. Review any exclusions.
2. Record a dual run with repeats. Attach [history receipts](fidelity.md)
   named `MODEL.json` in one directory. Measure both policies from reset
   to the same depth using independent observers. Preserve the original
   implementation, harness, inputs, environment and build instructions.
   Inspect [assurance](assurance.md) and replay the distinguishing trace
   separately on the implementation.
3. Complete the [per-model review process](gates.md) using the exact
   manifest, evidence and requirement digests. Use `review-template` for
   each affected run and record the decisions with a new dual run. Use
   `qualify` without pair reviews to obtain the latest pair digests.
4. Have another reviewer reproduce the comparison. For each pair they
   should inspect the intended contract, matched control, shared witness,
   limits and all evidence. Supply their JSON array with `--pair-reviews`.
   Each object requires the report's `pair_sha256`, a nonempty `reviewer`,
   a `decision` of `accept` or `reject`, and an `evidence` note pointing to
   the independent reproduction. Unmatched decisions block qualification.
5. After a revision, use `expand`, repeat the affected work and compare
   the retained runs with `regress`. Preserve the control when verifying
   a fix. Hand off the database snapshot, its digest, the pinned charter,
   receipts, review files and reports together.

## What a decision establishes

A single read transaction evaluates only the latest runs from the active
version. Conflicting, stale, missing or unreviewed cells block qualification.
Each pair must pass the ledger audit, all eight gates, a portable recheck
and a full bounded history check. The recorded control counterexample must
also contain a common prefix where a state or step observation used by the
formula differs. Full edge coverage alone can miss this distinction. For
example, depth three visits every LRU edge but stops before A, B, A, C.

The independent decision binds both stored runs, the charter, receipts,
checker identities and paired result. Changing these requires fresh review.
Distinct reviewer names are checked locally. Names do not authenticate
people, and a digest does not establish provenance. The operator must verify
the reviewers and origins separately. Recorded fairness and graph cycles
remain finite-model statements. Bounded API observations cannot certify
arbitrary longer histories, other environments or unlisted configurations.
