---
name: property-scout
description: Plan, execute, and review a bounded Property Scout verification campaign for an explicitly selected component and supplied models.
---

# Run a Property Scout campaign

Start from the component named by the user and the intended system requirements.
Work with trusted local code and evidence. Keep private implementation details and
observed traces out of public reports.

1. Identify the state machine, the representation of that machine, and the configuration.
   Record these separately. List the public API actions, initial conditions, observers,
   bounds, progress assumptions, environment and deliberate omissions. Compare each
   requirement with its source. Ask which outcomes are actually promised under the
   stated conditions. Include defaults and recovery behavior where relevant.
2. Prefer deterministic calls into the original implementation. Describe the state
   equality key. Check restore and replay using fresh objects, including alternate
   histories that merge into the same key. Track allowed event orderings and all
   choices the harness omits. Document why each state and step atom matches its name.
3. Use stable requirement IDs and source references. For example, distinguish a
   universal eventual response from the existence of a recovery path. For a
   per-request obligation bind both endpoints to the same request. Record any
   scheduling or fairness assumption explicitly. Do not infer an intended contract
   solely from successful executions.
4. Follow the persistent workflow in `docs/projects.md`. Run `discover` on the approved
   inputs and inspect constant observations, uncovered actions, unused facts and
   suggested questions. Keep unconfirmed suggestions outside the requirements.
   Freeze a charter independently of the available graphs. Declare expected
   controls, pin the requirement digests and preserve the reviewed charter hash.
   Use `init`, `plan --budget` and a named `batch`. Prefer dual checking when
   available. On interruption inspect `handoff` and `resume` the same plan.
   Keep the database, charter, receipts and tool versions together. Run
   `backup` before migration and `doctor` after restoring on a new worker.
5. Inspect each counterexample and replay it against the implementation when possible.
   Compare a deliberate failing control with the intended model under the same
   properties and bounds. Record mismatches in action order, observations or scope
   before attributing a result to the component. Check coverage warnings even when
   the declared trigger fires. Never fill in a human review on someone's behalf.
   Capture full histories from fresh instances on both policies. Test that
   both observers reach every graph edge. Replay the same actions with an
   independent oracle, and inspect `assure` for trigger and fairness evidence.
   Run `qualify` on the reviewed scope. Keep independent pair decisions
   separate from model reviews. See `docs/qualification.md`.
6. Use `charter` and `coverage` to select the next experiment. Prioritize missing or stale
   evidence, exercise missing branches, or improve the model. Enter a reviewed
   revision with `expand`. Change one axis at a time, keep a previously
   exercised control, and rerun the affected checks after a proposed fix.
   If identical unresolved outcomes recur, change an assumption or improve
   the next experiment explicitly before spending more budget. Use `regress --baseline` on like selections, and
   `report` for offline review. Preserve both positive and negative outcomes.
7. Report model counts and scope, raw verdicts, gate decisions, reproduction
   commands, checker identities, limits, unresolved questions and the next
   justified experiment. Distinguish fixture results from actual workflow comparisons.
