# Automatic drivers for finite state machines

Scout can turn a single-file, deterministic state machine into a bounded verification experiment. The six [print jobs](../examples/finite) implement the same behavior in different languages. They use three states and three actions. Submitting a draft queues it. Printing completes the job. Pausing leaves it queued. Completed jobs have no further actions.

## Start with a trusted example

Follow the [engine setup](../README.md#quick-start) first. Set SR_HOME to the absolute path of the pinned Stateright Frontends checkout. Put its stateright-engine executable on PATH or set SCOUT_ENGINE to its absolute path. Run these commands from the Scout repository root, using fresh output directories.

```bash
python3 -m scout analyze examples/finite/python --plan -o python-plan
python3 -m scout analyze examples/finite/python -o python-run
python3 -m scout analyze examples/finite/c -o c-run
python3 c-run/default/replay.py
```

Plan mode reads declarations without importing, compiling or executing the subject. Inspect the selected function, state and action order, return convention and initial state in plan.json. A full run executes the subject with the current user's privileges. A temporary build directory provides no isolation from the operating system. Only run trusted programs and generated scripts.

By default the first declared state is initial. To start in the queued phase, add `--initial-state Queued` to planning and analysis. If discovery returns multiple candidates, use a smaller input directory. The output directory should be outside the input directory.

## Supported declarations

| Input | Toolchain | Declaration contract |
|---|---|---|
| [Python](../examples/finite/python/print_job.py) | Python 3.11+ | Two top-level enums with simple assignments. A two-argument function takes state then action, with direct type annotations. The return type is the state enum, optionally including None. |
| [C](../examples/finite/c/print_job.c) | C11 cc | State and Action are typedef enums. Return State directly, or return bool or int and write to a final State pointer. Zero disables the action and one enables it. |
| [C++](../examples/finite/cpp/print_job.cpp) | C++17 c++ | State and Action are scoped enums. Return State or std::optional of State. An empty result disables the action. |
| [Java](../examples/finite/java/PrintJob.java) | Full JDK 17+ | One class in the default package with nested State and Action enums and an accessible static method taking both and returning State or null. |
| [JavaScript](../examples/finite/javascript/print_job.js) | Node 24 tested | Named ESM exports states and actions are constant string arrays. Export a synchronous function named step, transition, advance, reduce or nextState. Return a listed state string or null. |
| [TypeScript](../examples/finite/typescript/print_job.ts) | Node 24 | Same ESM contract with erasable type annotations. The exporter uses Node's native type stripping. No type checking takes place. |

Use simple distinct identifier labels and 1–32 members in each domain. The transition must give a defined result for **every** declared pair, including unreachable states. The entire logical state must be represented by the state value. Enum aliases, payloads, hidden state, clocks, nondeterminism, multiple files, external packages and custom build steps fall outside this contract. Standard library imports are fine. Declaration matching is intentionally conservative and syntactic. A candidate can still fail at build time. The generated exporters directly call the subject function and do not translate its body.

## What a run measures

1. Scout generates a source-language exporter. It evaluates the Cartesian product of the two domains in a fresh process twice, then once in reverse order. The third result is reordered before comparison. A malformed table, out-of-range result, exception, build error or inconsistency stops the run. Agreement cannot prove purity.
2. Breadth-first exploration starts at the selected initial state. Disabled actions are omitted and explicit self-loops retained. Each reachable state has an exact state label. The full declared observation vocabulary survives even when a state becomes unreachable.
3. Scout sends candidates through the pinned Stateright Frontends engine using Stateright-TL. No fairness constraint is added. Each terminal state repeats forever with no action. For the example, indefinite pausing is possible even though printing remains an option.
4. The generated Python SDK replay reads the native transition table directly. It independently constructs an sr.Model, checks reachability of every declared state and rechecks the shortlist plus up to three violated formulas. On a baseline comparison it uses the rechecked verdicts. The run requires matching verdicts and graph sizes. The SDK and Scout use the same engine and native transition data. Agreement tests the two bindings, without validating the chosen model against external intent.

Open review.html for hypotheses and traces. The default subdirectory contains the native driver, snapshots.txt, driver.json, graph.json.gz, replay.py and frontend.json. To rebuild a native driver, copy the original single file to the source_name in driver.json beside the generated driver. Use the recorded build and run arguments in that directory. A Python interpreter path may be machine-specific. Each line in snapshots.txt is a zero-based target-state index in state-major, action-minor order. A value of -1 denotes a disabled action.

## Reproduce the controls

```bash
SCOUT_SDK_TESTS=1 python3 -m unittest discover -s tests -p 'test_finite.py' -v
```

The suite checks the same graph fingerprint in six languages. In each language the suite replays a frozen baseline twice. One edit makes printing return to Draft. An equivalent edit makes the pause action explicitly return Queued instead of returning its unchanged argument. These are synthetic correctness controls. The [historical evidence audit](../benchmark/README.md#driver-coverage-audit) has a separate denominator.
