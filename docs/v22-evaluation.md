# Local v2.2 recovery comparison

The comparison exercises `run --checks` with graph-bound recovery checks on three self-contained APIs. The [frozen protocol](../evaluation/v22/PROTOCOL.md) specifies the claims, controls, scoring, review accounting, and trial order. The fixtures are small enough to enumerate completely. Each API has a recoverable configuration, a reachable functional change that prevents recovery, and an idle-only configuration that leaves recovery unexercised.

The manual control uses task-specific exhaustive tests that call the same local APIs directly. It atomically checkpoints each model, skips completed models on restart, re-reads each checkpoint and reruns the direct check, and replays failures through the API. Scout uses one database transaction per model with the portable campaign and opt-in native Stateright-TL recovery checks. It repeats the queries, audits the campaign, validates the retained checks, and reconstructs each returned recovery path for review. Both workflows receive the claim in advance. Independent adjudication validates the graph binding against the API, computes transitive closure, and replays concrete witnesses through the API.

## Results

Both workflows scored **9/9 in each of three paired trials**. Each trial produced three exercised passes, three failures reproduced by the independent adjudicator, and three unexercised outcomes. Each workflow retained nine per-model checkpoints. The checkpointed manual workflow used less wall time and CPU in all three pairs. It executes the predeclared contract directly and has no separate checker subprocess or project database. The Scout timings include the portable campaign, its audits, and the native evidence requested through the opt-in check. The [machine-readable results](../evaluation/v22/results.json) preserve all six runs with fixture digests, tool identities, timings and scores.

| Trial | Scout wall (s) | Manual wall (s) | Scout CPU (s) | Manual CPU (s) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0.167 | 0.073 | 0.172 | 0.073 |
| 2 | 0.165 | 0.075 | 0.164 | 0.075 |
| 3 | 0.163 | 0.054 | 0.166 | 0.054 |
| Median | 0.165 | 0.073 | 0.166 | 0.073 |

Both workflows replayed the same three witness histories. The first traps are reached after `enqueue` in the scheduler, `enqueue, enqueue, pause` in the queue, and `edit, save` in the editor. The frozen protocol mistakenly calls its longer control histories shortest. Those histories go through the changed actions and also end in traps. The scoring rule accepts any valid history to a trap, so the shorter witnesses satisfy it.

The review rubric allocated 27 pending decisions to each arm across the nine models. It calls for one judgment each on fidelity, matched negative controls, and assumptions per model. There were zero recorded reviewer decisions. This count reflects the work specified by the rubric. Scout also retained nine supplemental checks marked as requiring review per trial, separate from the 27 common rubric items. The legacy campaign also recorded nine open backend-agreement gates in each trial under its portable configuration and three failed reachability gates for the idle-only models. At the programmed review stage, Scout explicitly replayed six stored checker traces on the graph per trial, one per failed result and repeat. The manual control replayed three stored action histories on the API per trial. These counts exclude replays internal to the checkers and the independent adjudicator. Human review time, fixture and check authoring time, AI usage, and AI charges were unmeasured.

The scorer requires an exercised pass, a reproducible failure, or a completed check with no trigger exposure. In the idle-only cases, the opt-in result preserves `incomplete` with reason `constant-observable` and two raw verified checks. The scorer recognizes these cases as unexercised only when both raw checks agree and the settled-state count equals the total reachable state count. Raw and scored statuses are both archived.

This study concerns bounded recoverability on declared state machines. Its score does not measure CTL* generally, mapped histories, source discovery, proof of fidelity to another implementation, or qualified release decisions. The fixtures and manual predicates were authored together with the evaluation. Machine timings include the arm's evidence generation and programmed review. They depend on the machine and its load, and exclude shared fixture preparation and external adjudication. The experiment uses no interruption trials and makes no claim about interrupted or growing workloads.

## Reproduce

Use Python 3.11 or later on Linux, the 2.2 source checkout, and the pinned [native setup](extended.md). Set `SR_HOME` to the Frontends checkout and `SCOUT_ENGINE` to the Stateright-TL binary. Run from the repository root, choosing a new output directory.

```sh
python -m evaluation.v22.measure /tmp/scout-v22-comparison
python -m unittest discover -s tests -p test_v22_evaluation.py
```

Open `results.json` in the output directory for every trial's score and wall, user CPU, and system CPU time. Each trial keeps a process log and per-model evidence. The Scout trials keep the project database. The manual trials keep the source-bound checkpoints. The archived run used Python 3.12.16 on Linux x86-64 at checkout `972048a96e83deab7b9653776c500302dae8ba81`. A trial score is reproducible over the frozen inputs. Times are new measurements on each run.
