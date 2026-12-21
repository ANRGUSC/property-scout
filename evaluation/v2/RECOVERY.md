# How much work survives a process exit?

Run from the repository root with Python 3.11 or newer.

```sh
python -m evaluation.v2.recovery -o recovery.json
```

Use a fresh output filename or omit `-o` for stdout. The default uses the portable
checker. Add `--native` for dual checking with the [benchmark prerequisites](README.md).
Each invocation verifies the freeze, builds temporary projects, and starts 100
disposable worker processes. An unexpected exit, missing run, incorrect verdict,
or changed plan stops the evaluation with a nonzero exit. A report is written
only after every trial passes.

## Trial design

The 20 machines each have five configurations and three requirements per
configuration. Each trial plans all five configurations in sorted order on a new
database. A worker exits abruptly once, bypassing cleanup. The parent inspects the
durable handoff and resumes twice. Neither interruption nor resume changes the
frozen selection, verdict requirements or budgets.

| Exit boundary | Expected durable state for the target | Expected extra submission |
| --- | --- | ---: |
| Before dispatch of the selected model | Pending | 0 |
| After inserting its run, before inserting its checkpoint | Pending | 1 |
| After inserting its checkpoint, before advancing the cursor | Pending | 1 |
| After advancing the cursor, before SQLite commits | Pending | 1 |
| After SQLite commits, before the caller gets the result | Completed | 0 |

Each machine encounters each boundary in a separate trial. The target index is
the sum of the sorted machine index and boundary index modulo five. Thus each of
the 100 distinct configurations is targeted once. Every boundary occurs 20
times, four times in each position. There are 500 expected durable checkpoints
across these repeated trials.

The harness records actual model submissions on each side of the interruption.
It checks for contiguous run IDs, exact checkpoint contents for the committed
prefix, and identical plan digests. It compares both verdicts in each final
record with the frozen answers. A second resume must reproduce the complete
handoff with zero new submissions. The harness uses SQLite statement tracing
and the internal batch step function to place the exits. If transaction sequencing
changes, revisit these probes.

## Interpreting duplicate work

- `resubmitted_committed` counts submissions of models with durable checkpoints.
  Any such submission fails the evaluation.
- `resubmitted_uncommitted` counts interrupted models whose work had finished
  inside a transaction that never committed. These checks have to run again.
- `synthetic_scratch_duplicates` is a **synthetic comparison only**. It counts
  how many submissions would repeat if every interrupted trial discarded the
  database and submitted its entire five-model plan again. It includes both
  committed and uncommitted work. No competing workflow is measured.

One unit is a model submission, regardless of checker time. The internal second
pass, coverage probes and ledger audits are required work and do not count as
duplicates. This experiment measures process exits with local SQLite storage.
It cannot establish resilience to storage loss, a power failure or corruption.
It provides no estimate of human time saved or independent validation of models.

## Recorded portable run

The [trial records](recovery-results.json) show **100 successful restarts in
100 trials**. All 500 final checkpoints matched the expected model and run ID.
The interrupted workers retained 220 committed runs and the resumed workers
completed the remaining 280. Resume repeated zero committed submissions and
60 uncommitted submissions. The synthetic restart-from-scratch count was
280 duplicates, consisting of the same 60 plus all 220 committed submissions.
Compare parsed JSON when reproducing these records. The checked-in file stores
each trial on a single line.

The [dual-engine run](recovery-dual.json) exercised the same 100 interruptions
with native and portable checking. All 100 recovered and the trial records
matched the portable run exactly. The two runs share their inputs.
