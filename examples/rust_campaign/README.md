# Can a waiting urgent job starve?

Compile a two-slot Rust scheduler and compare its two dispatch policies. Then
run the violating schedules against a separate executable that calls the
original reducer directly. This example deliberately asks both configurations
to meet an urgent-first contract.

## Run

From the repository root, use Python 3.11+ and Rust 1.90 on Linux. Run only
trusted code. This example compiles and executes the Rust files in this
directory. Choose a fresh output directory for each experiment.

```sh
python -m examples.rust_campaign.reproduce scheduler-run
python -m scout report scheduler-run/scheduler.db -o scheduler-run/review.html
```

To compare the portable checker with the two native engines, first
[configure Frontends](../../evaluation/conformance.md). Then run

```sh
python -m examples.rust_campaign.reproduce scheduler-dual --backend dual
python -m scout report scheduler-dual/scheduler.db -o scheduler-dual/review.html
```

## Contract

The system starts empty. It accepts one pending job of each class. An attempt
to fill an occupied slot or dispatch from an empty system is disabled.
Scheduling is serial, with no idle, clock or fairness assumption. Each action
resets the service pulse unless it dispatches an urgent job.

| Requirement | Urgent first | Regular first |
| --- | --- | --- |
| An accepted urgent submission fills the urgent slot. | Verified | Verified |
| Dispatch serves any waiting urgent job first. | Verified | Violated |
| Every accepted urgent submission eventually receives service. | Verified | Violated |
| From every state, some schedule can serve an urgent job. | Verified | Verified |

The progress formula starts at the state **after** submission. A service
pulse at the source could belong to an earlier job. The last row is AG EF.
It permits starvation on some schedules if a path to service still exists
from every state.

## A schedule to inspect

Submit an urgent job. Repeatedly submit a regular job and dispatch. Under
regular priority, the urgent slot stays occupied forever. Under urgent
priority, the first dispatch serves the urgent job. The regular-first
configuration implements its own intended policy correctly.

The exporter finds six states and eleven transitions for urgent priority,
five states and nine transitions for regular priority. Its keys include
all three Boolean fields. Each policy gets a compiled driver which runs
twice. Scout rebuilds the graph from the recorded snapshots during staging,
registers both graphs in SQLite, repeats the verification batch and audits
both ledgers. Raw verdicts are listed above. The final gate decisions remain
inconclusive because the example supplies no human reviews.

In the output directory, inspect the copied Rust files under `src/`, generated
drivers and observations under `generated/`, and the staged campaign and
provenance under `staged/`. Open `api-replays.json` for the prefix and two
cycle traversals for every primary counterexample in each run, including
the second checker's witnesses in dual mode. The replay program takes only
the policy and action names. The Python harness compares all observed fields
with the graph and checks the two adverse behaviors directly. For priority,
it requires a dispatch with both slots full that clears only the regular
slot and emits no urgent-service pulse. For progress, it checks that no
urgent service follows the submission throughout the suffix and loop. Repetition
follows from deterministic transitions and equal concrete states at the cycle
boundary. These checks cover the bounded reducer with serial calls. They
provide no guarantee for concurrent dispatchers or other queue capacities.
