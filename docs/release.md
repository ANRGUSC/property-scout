# Property Scout 2.3 release assessment

[Discovery](induction.md) ranks hypotheses on one explicit graph. Transfer
checks use a second graph with the same observable vocabulary. All
suggestions require review. [Five implementation studies](../evaluation/v23/README.md)
found 13 reference matches among 50 suggestions and eight failed transfers.
The CLI retains the existing portable installation and database schema.

# Property Scout 2.2 release assessment

The 2.2 candidate adds opt-in supplemental branching-time and client-history
observations to retained project runs. The ordinary requirement ledger and
human review gates are unchanged. See the [unified evidence guide](v22-unified.md)
for details, [three adoption examples](v22-adoption.md) for locally controlled
functional models, and [comparative evaluation](v22-evaluation.md) for the
strong manual checkpoint control.

| Evidence | Recorded outcome | Scope |
|---|---|---|
| Scheduler, pausable FIFO, document register | 3 examples, 9 configurations, 12 integrated observations | Local finite models, controlled reference and comparison behaviors |
| Mapped document histories | 2,772 histories agree with an independent ordering oracle | Fixed two-client operation sequence and all 924 orderings per configuration |
| Independent paired comparison | 9/9 dispositions for each arm in all three trials | Predeclared recovery checks on three small local APIs |
| Cost | Manual per-model checkpoints are faster on this comparison | Machine timing includes programmed evidence review; authoring, human review time and AI charges were unmeasured |

The opt-in checks run twice and store both raw observations. A raw pass is
not a qualified requirement. Constant observations, incomplete path coverage
and bounded-resource exhaustion remain visible. Graph and tool digests
provide consistency checks and provenance, not a cryptographic attestation
of a trusted reviewer. Supplementary checks are retained by explicit `run`.
Automatic batch scheduling, charter coverage, and regressions continue to
operate on the ordinary requirement language. No arbitrary implementation
completeness claim follows from model results.

## Archived Property Scout 2.1 release assessment

Optional [branching and history checks](extended.md) produce evidence for
review. They do not confer approval or extend the campaign requirement language.

With Frontends v0.4.0 the [2.1 replay](../evaluation/extended-replay-2.1.json)
reproduced the [original study](../evaluation/extended-benchmark.md) on all
four default panels. CI excludes timing and environment fields from comparison.

| Question | Result |
|---|---|
| Does branching improve detection on the original 16 cases? | All ranked LTL checks distinguished 9. Adding branching still distinguished 9. |
| Can branching distinguish equal visible traces? | Both controlled pairs were distinguished and the equivalent controls passed. |
| Do the mapped history contracts distinguish event values correctly? | All 9 changed histories flagged, no flags on the 9 legal renamings. The cases were designed for those contracts. |
| Did the native upgrade change checker agreement? | 79,060 agreements and 100,672 witness replays. Each of three configurations matched 300 expected decisions. |
| Can interrupted work survive? | Dual checking recovered after 100 forced exits across five transaction boundaries, with zero committed submissions repeated. The upgrade test resumes a 2.0.0 portable batch using the installed 2.1 wheel. |

Run `python -m evaluation.extended_benchmark -o replay.json` from a checkout
after the [native setup](../README.md#native-setup). The original driver
measurements and engine timings remain historical. The default replay uses
frozen graphs and controlled examples. It does not rerun those two optional
panels or establish a new throughput gain.

## Archived Property Scout 2.0 release assessment

**2.0.0 · Automated bounded verification**

The paired interruption and cumulative approval benchmarks meet the
coverage and duplicate-work targets for those scenarios. A stable,
one-model-per-manifest workflow can be faster. The measurements support
no general estimate of developer or agent productivity.

The previous release identified candidate properties. The project workflow
in the previous project version introduced explicit requirements, portable checking, an
audited SQLite ledger and review gates. Version 2.0 adds durable
model-by-model execution, handoffs, a coverage denominator independent of
the available models, full-history comparisons, paired control qualification,
and an offline installation with migration and recovery tools.

The checker reduces repeated manifest parsing and checks simple local invariants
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

## Independent installation and API evidence

Three separate agents installed the 2.0.0 wheel in clean environments
outside the checkout on one Linux x86-64 host. Their test wheel SHA-256
was `f7a2c956f6b330ce1333033eeaf1507e50105b28a682c960fdab6148651569ae`.
A rebuild can have different distribution metadata. Verify release
downloads against the checksums included with the release.

- [Python 3.11](../evaluation/v2/stable/operator311.json) resumed the portable queue and replayed the stalled-worker trace.
- [Python 3.13](../evaluation/v2/stable/operator313.json) restored a dual batch into a second installation and resumed twice without duplicate work.
- [Python 3.14](../evaluation/v2/stable/operator314.json) preserved RC2 history, rejected mixed-checker resume and ran a fresh 2.0.0 batch.

The separate [API holdout](../evaluation/apis/README.md) matched **45/45**
predictions in nine configurations across SQLite, BytesIO and
BoundedSemaphore. All 84 primary and secondary violation traces replayed
on real objects. Independent agents reviewed the contract and the recorded
evidence. Each of the four Python versions from 3.11 through 3.14 reproduced
the same results on Linux. This satisfies the bounded three-family fidelity
check under procedural separation in a shared workspace. There was no
external human review or physical sequestration.

## Effect of interruptions and incremental approvals

RC2 had gained 27.4% including review. The [unchanged protocol](../evaluation/real/PROTOCOL.md)
was run again after optimizing tableau expansion, ledger comparison and
checkpoint access. The [three paired runs](../evaluation/real/results/replication.json)
retained 845, 845 and 880 validated decisions versus 585 on the previous
nine-model project transactions at equal CPU including full review.
The median coverage gain was **44.4%**, and duplicate passes fell
**92.9%** from 112 to 8. The [interactive report](../evaluation/container_report.py)
shows every cutoff. The previous workflow with external per-model
checkpoints tied the batch at equal pass budgets. Both uninterrupted
workflows scored 900/900.

In the separate [growing deque study](../evaluation/growth/README.md),
one new capacity per approval produced **65.5%** more validated decisions
in the median than the original pilot B script on cumulative manifests.
Duplicate submissions fell to zero. The same script with stable individual
manifests outperformed Scout by retaining 144 vs 105 decisions at the
median matched cutoff. The candidate also trailed in the eight-at-a-time
and single-approval controls. Original B and Scout use different checking
backends. All of the comparative runs are automated. Human operator and
inference time during execution are zero by design, and harness authorship
is excluded. The comparisons concern these fixed schedules and policies.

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

## Independent review

A separate agent checked all 84 interruption logs and six databases against
the recorded costs and frozen predictions. A second release reviewer
recalculated both study summaries, checked all 48 deque graphs and compared
the 15 growth logs against the recorded results. The reviewers accepted
the measured interruption gain and the bounded release scope, conditional
on publication of the limitations, current clean installs, regression tests
and green hosted CI. These are agent reviews. No human sign-off on the
specific implementation properties is implied.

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
python -m evaluation.real.confirm evaluation/real/results/replication.json
python -m evaluation.growth.measure evaluation/growth/results.json
python -m evaluation.container_report report.html
python -m unittest evaluation.apis.test_capture evaluation.apis.test_verify -v
python -m evaluation.apis.verify api-output
python -m evaluation.conformance --full
python -m evaluation.v2 run --native --evidence suite-output
python -m evaluation.v2.recovery -o portable.json
python -m evaluation.v2.recovery --native -o dual.json
python -m examples.lru_cache.rehearse cache-run --backend dual
python -m examples.lru_cache.cross_runtime
python -m examples.rust_campaign.fidelity scheduler-run --backend dual
python evaluation/v2/pilot/replay.py pilot-output --candidate-version 2.0.0 --wheel dist/property_scout-2.0.0-py3-none-any.whl
```

The [pilot](../evaluation/v2/pilot/README.md) needs the original Git history.
Compare parsed JSON with the archived reports. Verify tool identities before
comparing runs. Record the source commit and installed wheel digest alongside
your results.
