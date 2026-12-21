# Property Scout 2.0 release assessment

**Candidate 2.0.0rc2 · Stable release on hold**

The review-inclusive coverage gain falls short of the release target.
The original-workflow total-cost comparison, exact-commit hosted CI and
independent release approval must also close before a stable tag.

The previous release identified candidate properties. The project workflow
already on main introduced explicit requirements, portable checking, an
audited SQLite ledger and review gates. This candidate adds durable
model-by-model execution, handoffs, a coverage denominator independent of
the available models, full-history comparisons, paired control qualification,
and an offline installation with migration and recovery tools.

RC2 also reduces repeated manifest parsing and checks simple local invariants
with a bounded edge scan. Ineligible or inconclusive scans fall back to the
tableau. Read the [upgrade notes](maintenance.md) for active batches.

## Evidence

| Question | Recorded outcome | Boundary |
|---|---|---|
| Do checkers agree? | [79,060 paired queries](../evaluation/conformance.md), 100,672 witness replays | Generated finite queries |
| Do known controls give the predicted answers? | [300/300 per checker configuration](../evaluation/v2/results.json), 220 positive and 80 negative, 20 equivalent pairs | 100 authored scenarios, 20 finite machines in four application domains, three recurring contract forms |
| Can the worker survive interruption? | [100/100 portable and 100/100 dual](../evaluation/v2/RECOVERY.md), 500 checkpoints per backend, zero committed resubmissions | Process exits at five transaction boundaries on local SQLite |
| Does a real API distinguish policies? | [Python cache](qualification.md), 1,365 prefixes per policy with independent list oracle and [matching Node Map observations](cross-runtime.md). [Compiled Rust scheduler](../examples/rust_campaign/FIDELITY.md), 43 per policy | Depth five, three implementations of two teaching examples |
| Do unreviewed claims stay open? | [Qualification tests](../tests/test_qualification.py) cover absent controls, pending reviewers, synthetic acceptance, ambiguous assignments and later evidence | Test-only decisions never count as release approvals |
| Can a new operator use the wheel? | [Offline installation, migration and restore](maintenance.md) exercised on Linux with Python 3.11 through 3.14 | Check hosted CI on the exact proposed release commit for other platforms |
| Does the RC improve workflow outcomes? | [Four pilots](../evaluation/v2/pilot/README.md) each scored 60/60. The second operator reproduced all 64 recorded violation traces in D. | Equal assigned tasks. Different implementations and overhead. No measurement of inference cost |
| Does checkpointing change useful coverage? | [Container study](../evaluation/real/README.md) with 360 passes per arm. 880 vs 585 validated decisions and 8 vs 112 duplicated passes | Interrupted nine-model transactions. External single-model checkpoints tie the candidate. Both uninterrupted arms score 900. |

The frozen benchmark contains four application domains over one common graph
format. They are not four independent implementation families. The fixture
suite, the cache and scheduler studies and the agent pilot answer different
questions. Their counts must not be added together as distinct validations.

## RC2 installation and API evidence

Three separate agents installed the same wheel outside the checkout on a
shared Linux x86-64 host. The wheel was built from
[37a2b24](https://github.com/ANRGUSC/property-scout/commit/37a2b24532fb6e7795b32f11ecdec4204862717c).
Its SHA-256 was `bfb130195870f70b4db1bc720180a623166354b8f8daf841b59a8cdfef68caf7`.
Later changes cover evaluation, documentation and CI only.

- [Python 3.11](../evaluation/v2/rc2/operator311.json) resumed the portable queue and replayed the stalled-worker trace.
- [Python 3.13](../evaluation/v2/rc2/operator313.json) restored a dual batch into a second installation and resumed twice without duplicate work.
- [Python 3.14](../evaluation/v2/rc2/operator314.json) preserved RC1 history, rejected mixed-checker resume and ran a fresh RC2 batch.

The separate [API holdout](../evaluation/apis/README.md) matched **45/45**
predictions in nine configurations across SQLite, BytesIO and
BoundedSemaphore. All 84 primary and secondary violation traces replayed
on real objects. Independent agents reviewed the contract and the recorded
evidence. Each of the four Python versions from 3.11 through 3.14 reproduced
the same results on Linux. This satisfies the bounded three-family fidelity
check under procedural separation in a shared workspace. There was no
external human review or physical sequestration.

## Effect of interruptions

Against the previous nine-model transactions, the batch reduced duplicate
passes by **92.9%**. It increased validated decisions by **50.4%** at a
fixed pass count, **34.2%** at equal worker CPU and **27.4%** at equal
CPU with the full review cost reserved. The CPU figures are medians of
[three cache-isolated pairs](../evaluation/real/README.md#final-cost-comparison).
The review-inclusive result misses the 30% target. Claims of a productivity
gain across workflows remain unsupported. The [report generator](../evaluation/container_report.py)
lets you explore the measured cutoffs offline.

## Conditions for a stable release

- Reproduce all controls and traces, require zero unexplained checker
  disagreements and incorrect promotions, and recover every tested interruption.
  Require green CI on the candidate commit and three independent clean installs.
- Evaluate at least three implementation families with independent contract
  review. Use a newly sequestered suite with multiple representations or
  configurations per machine. Keep existing predictions frozen.
- Measure at least 30% more independently validated coverage and 50% less
  repeated work against the original workflow at matched total cost.
  Use a fresh task set with enough headroom for improvement. Count model
  calls, operator time, checker time, compute and review work. Record each
  change of assumptions. Predefine incomplete, unsupported and duplicate
  work and retain unsuccessful submissions.
- Publish the resulting evidence and obtain independent release review
  before tagging or distributing a stable package.

The new container study covers three standard-library implementations of
a single bounded contract. The oracle and implementations were written
separately by agents with a shared workspace. This provides a reproducible
stress test of process interruption. It leaves open total-cost gains against
the original workflow with operator and inference work, generalization of the
performance effect to other applications and independent release acceptance.

The earlier controlled interruption study repeated 60 uncommitted submissions
versus 280 hypothetical duplicates from discarding every checkpoint.
That is a 78.6% reduction against a synthetic restart policy. Both original
pilot workflows already avoided resubmitting committed checks. The observed
comparison cannot establish either productivity threshold.

## Reproduce the checks

Use a clean checkout with the [pinned native tools](projects.md), Rust 1.90,
Python 3.11+, Node.js 18+, and a [fresh wheel](maintenance.md). Use new output paths.

```sh
python -m unittest discover -s tests -v
python -m unittest evaluation.real.test_oracle evaluation.real.test_score -v
python -m evaluation.real.sweep
python -m unittest evaluation.apis.test_capture evaluation.apis.test_verify -v
python -m evaluation.apis.verify api-output
python -m evaluation.conformance --full
python -m evaluation.v2 run --native --evidence suite-output
python -m evaluation.v2.recovery -o portable.json
python -m evaluation.v2.recovery --native -o dual.json
python -m examples.lru_cache.rehearse cache-run --backend dual
python -m examples.lru_cache.cross_runtime
python -m examples.rust_campaign.fidelity scheduler-run --backend dual
python evaluation/v2/pilot/replay.py pilot-output --candidate-version 2.0.0rc2 --wheel dist/property_scout-2.0.0rc2-py3-none-any.whl
```

The [pilot](../evaluation/v2/pilot/README.md) needs the original Git history.
Compare parsed JSON with the archived reports. Verify tool identities before
comparing runs. Record the source commit and installed wheel digest alongside
your results.
