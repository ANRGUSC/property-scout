# v2.2 local evaluation protocol

This protocol is frozen in Git before running either comparison arm. The purpose is to test whether a bounded evidence workflow changes correct decisions, review work, or process cost relative to a competent manual workflow with explicit per-model checkpoints.

## Workloads and controls

Use only deterministic, self-contained examples in this checkout. Each scored family has one declared input alphabet, initialization, depth bound, and scoped requirement. Compare a reference implementation, a single functional behavior change inside that bound, and an explicit no-exposure configuration. Keep workload code, bounds, and reference statements fixed within each pair of runs. Use the same available transition and state observations for the two arms. Record the checkout, installed engine identities where applicable, commands, limits, and fixture digests with the results.

The behaviors are authored for this comparison. The independent adjudicator computes expected decisions from the declared specification, without importing either arm's rules or reading either result. It independently verifies that the in-scope behavior change is reachable and that the withheld trigger cannot be exercised. Candidate program output alone cannot set the expected label. Publish the adjudication and all scored rows, including unexpected decisions.

## Arms

- **Scout** runs the local v2.2 bounded evidence workflow, retains its report, and extracts its bounded candidate decision and replay evidence. Any documented review still outstanding must be visible.
- **Manual** uses a hand-written exhaustive rule check against the same executable inputs within the same bound. It keeps one atomic checkpoint per model, checks occurrence of the same trigger, and saves a concrete action sequence for each failing requirement. A second read replays that sequence and checks the saved outcomes. It can skip already completed models on restart. This is a strong task-specific control. It has the benefit of knowing the contract before writing its tests.

Preparation of bindings, fixtures, and manual predicates is excluded from runtime. Record what preparation and review the comparison omitted. No user study, model calls, or interactive review sessions are assumed.

## Scoring

Score each predeclared model and claim as one point when both the disposition and its supporting evidence agree with the adjudicator. The dispositions are **exercised pass**, **reproduced failure**, and **unexercised**. A pass needs evidence that the whole bound completed and that the trigger occurred. A failure needs a concrete in-bound history whose observations independently replay and violate the requirement. An unexercised result needs completed enumeration with zero trigger hits. Count a missing row, malformed evidence, timeout, incomplete run, unexpected abstention, duplicate row, or unsupported verdict as zero. Also publish per-disposition counts. An externally adjudicated, correct bounded disposition may still require review in the workflow.

Each arm sees the same claims. Count completed and open review items by type where the arm records them. Record the number of model checkpoints, failure replays, and explicit reviewer decisions separately. An algorithmic audit and a review item count do not establish minutes of human effort. Report human review time, API requests, tokens, and AI charges as unmeasured unless directly observed. Do not impute savings from file counts or process time.

## Process timing

Run three sequential pairs, with order Scout/manual, manual/Scout, Scout/manual. Use fresh output directories and retain each run. Time the complete invoked process tree, including evidence production and the arm's programmed review before adjudication. Measure wall time with a monotonic clock and child user plus system CPU via the operating system. Disclose environment details and publish all observations and medians, without significance or scaling claims. Do not use interruption throughput unless an interruption trial is separately specified. Score correctness for every trial.

If an arm depends on a v2.2 feature that cannot run in the environment, document the missing dependency and report that arm's measurements as unavailable. Keep portable and native measurements distinct if both are available. Any departure from this protocol must be stated with the results.

## Frozen fixture matrix

This implementation uses complete finite-state saturation for recovery, so the bound is the set of listed operational states and action names below. Cycles can repeat indefinitely and no fairness assumption applies. The same property is scored once per model. It asks whether every reachable state can get back to the settled initial state (AG EF settled). Exposure requires a reachable unsettled state. The three fixed configurations per family are `reference`, `changed`, and `idle-only`, with expected dispositions of exercised pass, reproduced failure, and unexercised respectively. Idle-only disables activation. Each configuration is freshly initialized.

| Family | Initial/settled state | Activation | Control change and predeclared shortest witness |
| --- | --- | --- | --- |
| Job scheduler | idle | enqueue | Finishing a launched job holds its slot permanently. `enqueue, launch, finish` |
| Pausable queue | empty | enqueue | With two entries, resuming a paused consumer leaves both entries stranded. `enqueue, enqueue, pause, resume` |
| Document editor | synced | edit | A sync can switch to local-only mode. Subsequent local edits and saves can cycle without a way to sync. `edit, save, sync` |

The registered legacy campaign includes the same recovery claim because a project requires a manifest requirement. Scout's score uses the opt-in `run --checks` recovery result and the replayable artifact committed with each model run. Timing includes the standard campaign's check, repeat, and audit. The manual arm uses two exhaustive evaluations of the explicit source API with the second checking the checkpoint. It also replays retained counterexamples. Scope and interpretation remain pending human actions for both arms. Engine/environment preflight and preparation of graph files and the check request are outside timing.
