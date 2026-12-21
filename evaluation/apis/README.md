# Does a counterexample survive contact with the API?

We compared three independent standard-library API families against
[contracts](CONTRACT.md) and [predictions fixed in advance](https://github.com/ANRGUSC/property-scout/commit/2bf1a5fad53fef092490355d05baeab861c93c13).
All 45 verdicts agreed across the oracle, Stateright and the portable
checker on both attempts. [Results](results.json) matched on Linux CPython
3.11, 3.12, 3.13 and 3.14. Repeating on other interpreters adds no new
decisions.

| API | Configurations | Histories through depth 4 | States | Transitions | Satisfied | Refuted | API replays |
|---|---:|---:|---:|---:|---:|---:|---:|
| SQLite transactions | 3 | 2,343 | 22 | 110 | 8 | 7 | 28 |
| BytesIO streams | 3 | 1,023 | 28 | 112 | 7 | 8 | 32 |
| BoundedSemaphore | 3 | 363 | 9 | 27 | 9 | 6 | 24 |

## Three short counterexamples

- **Transactions.** Start at 2. A single `put0` outside a transaction
  commits a change. The available writes can never recreate 2. The
  recovery checker produces a finite path and checks that its destination
  cannot reach the initial state.
- **Streams.** Start at `AB` and read one byte. B is still available,
  refuting the claim that every read exhausts the stream.
- **Permits.** Acquire twice at capacity one. The second nonblocking call
  returns false. The probe, in contrast, restores the permit count.

These are deliberately strong requirements for the client. The SQLite
case depends on the command alphabet. The stream bound belongs to the
adapter. The single-threaded semaphore check makes no scheduling or
fairness claim.

## Reproduce and inspect

From the checkout root with the [native prerequisites](../../docs/projects.md)
and Python 3.11+, use a fresh output path.

```sh
python -m unittest evaluation.apis.test_capture evaluation.apis.test_verify
python -m evaluation.apis.verify api-output
python -m scout doctor api-output/sqlite/project.db --require-native
python -m scout export api-output/sqlite/project.db --run-id 3
```

Each folder retains raw observations, graphs, a campaign manifest and a
resumable database. Omit the output path to use temporary storage. The
harness starts each batch, stops after the first model, then resumes.
Both native and portable violations on both executions must replay by
calling the real API on each prefix from reset. This yields four replays
per refuted requirement. Scout separately validates graph traces,
including cycles and recovery traps. Human review stays open.

Separate agents wrote the reference transition system and the capture
code from the same specification. A third reviewed the contract.
Separation was procedural in a shared workspace. Capture explores the
graph from reset and tests all histories through depth four in both
orders. Claims about longer histories depend on the state abstraction.
The exercise measures fidelity and checker correctness. It is separate
from the [timed interruption study](../real/README.md).
