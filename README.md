# Property Scout

Check a stated requirement against a finite model, replay the counterexample and
decide what to check next. The **v2 campaign workflow** keeps a local history
of model revisions, requirements and evidence. **2.3.0** supports
bounded verification of explicitly approved finite models. See the
[release evidence and limits](docs/release.md).

The [container benchmark](evaluation/real/README.md) compares 900 claims
across Python, C++ and Rust. It includes the previous campaign runner and a
separate control that explicitly checkpoints each model. In the median of three paired
interruption trials the batch retained 44.4% more independently validated
decisions at equal CPU including review, with 92.9% fewer duplicate passes
than the previous nine-model transactions. Pre-existing per-model
checkpoints tied the batch on pass count. The [expanding-scope study](evaluation/growth/README.md)
shows when stable single-model manifests are faster. The [API study](evaluation/apis/README.md)
replays violations against SQLite, byte streams and bounded semaphores.

## Campaign 2.4 preview

- [Learn from multiple configurations](docs/generalize.md) with `induce --train`, including delayed responses.
- [Extract contract hints](docs/contract-hints.md) from assertions, tests and documented rules.
- [Resume exploration](docs/pursuit.md) across approved graphs with a persistent budgeted queue.

The [ten-case evaluation](evaluation/v24/README.md) found better transfer
and slightly lower reference recall with two training graphs. All three
features are opt-in. Review each hypothesis before adoption.

## New in 2.3

[Infer event guards and effects](docs/induction.md) from one graph and
test the suggestions on a second configuration. In [five implementation
studies](evaluation/v23/README.md), the first ten suggestions per case
recovered 13 of 30 independently written obligations. Eight of 50 suggestions
failed on a second configuration. Every suggestion needs review.

```sh
python -m scout induce examples/requirements/drain.json --against examples/requirements/stalled.json -o review.json
```

## Added in 2.2

Keep explicitly specified branching-time and client-history observations
with the ordinary retained project run. Supply `--checks` to `run`;
the stored specification, model and native tool fingerprints, first and
repeat outcomes, limits and review status travel with the database.
The [supplemental check guide](docs/v22-unified.md) defines the supported
formats and shows how to inspect the evidence. All supplemental observations
require human review. They do not change the existing campaign gate decisions.

Try three [functional assurance examples](docs/v22-adoption.md) or reproduce
the [paired recovery comparison](docs/v22-evaluation.md). Both arms matched
all nine expected dispositions in each of three trials. The checkpointed
manual control was faster on those small, predeclared cases.

## Added in 2.1

Ask whether recovery is still possible from every reachable state, even
if some executions never recover. Compare a frozen set of branching
hypotheses across revisions, or check explicitly mapped client histories.
These [native extensions](docs/extended.md) require Frontends v0.4.0.
The standalone commands are still available. To retain explicit checks in a campaign, use the 2.2 extension above.
The command `history` still lists runs. Use `check-history` for client events.

## Start with the installed wheel

[Install from source or an offline wheel](docs/maintenance.md) with Python 3.11+.
The queue example ships with Scout. Run these commands in a fresh directory.

```sh
property-scout example queue
property-scout init queue.db queue/campaign.json --model drain --model stalled
property-scout batch queue.db --name first --model drain --model stalled --max-models 1
property-scout handoff queue.db --name first
property-scout resume queue.db --name first
property-scout charter queue.db queue/charter.json
property-scout report queue.db -o stalled.html
```

The second process picks up the stalled worker. The two model runs produce
three raw successes and one counterexample. The charter also identifies two
missing API checks. All six targets still need review. Batch completion means
the work was recorded. The HTML report shows only the latest model run.

## Reproduce a policy difference

From a checkout, run the following standard-library experiment and open
**cache-run/index.html**.

```sh
python -m examples.lru_cache.rehearse cache-run
```

After reads **A → B → A → C**, the two-slot LRU cache evicts B.
The FIFO control evicts A. The rehearsal starts with a missing configuration,
adds it, stops halfway, restores a backup, resumes, checks 2,730 histories,
and replays both counterexamples on fresh Python objects. The portable run
leaves second-checker agreement open. With the [native engines](docs/projects.md)
configured, use a new directory and add `--backend dual`.
[Independent review](docs/qualification.md) is required in either case.

## Try a campaign directly from the checkout

From a fresh checkout, run the following commands. They need only Python and its
standard library. Use a new database filename.

```sh
python -m scout init queue.db examples/requirements/campaign.json --model drain --model stalled
python -m scout run queue.db --budget 2
python -m scout report queue.db -o review.html
python -m scout coverage queue.db
```

Open **review.html**. Three bounded checks pass and one fails. Follow the stop
action in the stalled worker to see why its queue never empties. The overall
assessment stays inconclusive until independent checking and human review are
complete. The raw failure remains available.

| Goal | Start here |
|---|---|
| Pause, restart or transfer a campaign | [Batch guide](docs/batch.md) · [Backup and recovery](docs/maintenance.md) |
| Define intended coverage and review matched controls | [Charter](docs/charter.md) · [Qualification](docs/qualification.md) |
| Validate state keys and actual behavior | [History receipts](docs/fidelity.md) · [Assurance](docs/assurance.md) · [Compiled Rust example](examples/rust_campaign/FIDELITY.md) |
| Inventory the models and see which claims use each observable | [Discovery and candidate questions](docs/inventory.md) |
| Persist runs, choose the next experiments and compare revisions | [Campaign guide](docs/projects.md) · [Planner](docs/planner.md) |
| Import a generated Go or Rust scenario | [Artifact bridge](docs/bridge.md) · [Rust scheduler](examples/rust_campaign/README.md) |
| Model a mutable API and replay a failure on actual objects | [OrderedDict cache experiment](examples/lru_cache/README.md) |
| Check a single manifest with one or two engines | [Standalone checks](docs/campaign.md) · [Portable checker](docs/portable.md) |
| Understand a verdict and what still needs review | [Eight gates](docs/gates.md) · [Witness replay](docs/witness.md) · [Offline audit](docs/audit.md) |
| Examine the experiments | [Checker agreement](evaluation/conformance.md) · [Coverage study](evaluation/coverage-study.md) |
| Guide a coding agent | [Campaign workflow for agents](skills/property-scout/SKILL.md) |

The native and portable checkers agreed on 79,060 paired finite-model queries.
That result concerns the tested inputs. In a separate diagnostic study, six
of eight planted formula problems were flagged even though all eight triggers
were reachable. The [earlier blinded pilot](evaluation/blind-scheduler/) found
no detection advantage over the direct workflow.

## Source-based discovery

Run a bounded verification experiment from a source checkout. Property Scout detects supported transition APIs, generates a compiled driver, chooses observable events and facts, tests temporal properties through [Stateright Frontends](https://github.com/ANRGUSC/stateright-frontends) and [Stateright-TL](https://github.com/ANRGUSC/stateright-tl), and produces an offline debugger. It can also turn a subset of the results into machine-checked Lean theorems.

**Evidence.** The [agent comparison](evaluation/README.md) used six independent agents and three real repositories. At ten checks per system, agents using Frontends alone and Scout-assisted agents each caught 18/18 planted changes. The unattended shortlist caught 8/18. [Explore each change](evaluation/Agent-Study.html) in a local browser. [Inspect the 33 generated SDDE proofs](evaluation/lean/Scout.lean). The earlier manual pilot is archived below.

### Native setup

Use a trusted checkout on Linux with Python 3.11+, Git, Rust 1.90 with Cargo and, for the Go experiment, Go 1.24.6. The CLI has no Python runtime dependencies. Build the engine once. The pinned frontend engine depends on Stateright-TL revision `15a1d9b36decf867338e4113f81462b2a5670391`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install .
git clone https://github.com/ANRGUSC/stateright-frontends ../stateright-frontends
export SR_HOME="$(cd ../stateright-frontends && pwd)"
git -C "$SR_HOME" checkout 0f71a036a204efaf4f9470151e1e750e59e365b8
make -C "$SR_HOME" engines
export PATH="$SR_HOME/engine/target/release:$SR_HOME/engine-upstream/target/release:$PATH"

git clone --branch v3.6.0 --depth 1 https://github.com/etcd-io/raft ../raft
property-scout analyze ../raft --plan -o plan
property-scout analyze ../raft --storage-fault -o experiment
```

Open `experiment/README.md` and `experiment/review.html`. Select the storage-fault comparison and the queue of properties that distinguish a variant. Follow the restart in the failing trace. The injected change rewrites A to X in simulated storage. Use `property-scout analyze ../raft` for a normal analysis without fault injection. The default output is `scout-run`. Use a fresh directory per run. The equivalent source entry point is `python3 -m scout`.

The command compiles and executes the selected project. Use `--plan` for read-only discovery first. Run only trusted code and reports. An unsupported repository gets a source inventory and a nonzero exit. Multiple detected APIs require narrowing the input path. A general codebase may need the [manual workflow](docs/discovery.md).

### Extended verification (issue #2)

The new opt-in workflow adds branching-time recoverability and CTL* hypotheses, bounded client-history checking, audited graph quotients, and richer source-bound fault harnesses. Existing LTL experiments and frozen study pins remain unchanged.

```bash
property-scout analyze ../raft --branching -o extended
property-scout fault-graph ../raft -o raft-faults.json.gz
property-scout branch raft-faults.json.gz -o branching.json
property-scout mine raft-faults.json.gz -o temporal.json
```

See [extended verification](docs/extended.md) for supported APIs, history mappings, regression checks, and limits.

### What gets generated

| Recognized interface | Bounded environment | Observations |
|---|---|---|
| Go RawNode with Ready, Advance, BasicStatus, Campaign and transport callbacks | 36 schedules over three replicas, one write, optional isolation, healing, three heartbeats and one restart | Leader count, durable replication, per-node commitment of A and applied progress |
| Rust prepare/vote protocol with on_timer, on_frame and peer fields | A single transaction with arbitrary delivery order and all willingness assignments. Separate final-message loss experiment | Recorded votes, unanimity, conflicting decisions, actual reports per peer and completion |
| Rust reducer `fn f([flag: bool,] state: S, action: A) -> Option<S>` | Default initial snapshot, all unit variants and both flag settings when present | Public scalar fields, nondefault values seen in reachable states, action availability and effects |

Go and network drivers specialize protocol templates for the detected API. The Raft template supplies a per-replica value observer motivated by an earlier manual experiment. No claim of independently inventing that observer is implied. The reducer generator synthesizes calls, field keys and actions from source declarations and uses a separate projection for observations. It requires a self-contained module, Copy and Default state, public scalar fields and a simple public unit enum. Declaration recognition is syntactic and deliberately narrow. The compiler checks the generated code. Review the proposed environment and the completeness of the key before using the results.

Each driver runs twice. Inconsistent observations on a shared input prefix or a repeatability failure stop the experiment. The Go environment explores a tree of input prefixes, with deterministic FIFO network draining between actions. It omits other timing and message interleavings. The Rust environment enumerates all enabled successors for each complete harness state and stops on overflow or its 10,000-state limit. Terminal dead ends repeat the last state with no event. No fairness assumption is added to automatic runs.

The tool evaluates up to 600 priority candidates per reference scenario by default. It reserves review slots for hazard absence, durability and completion and fills remaining slots by sensitivity to synthetic edits. It separately discovers Boolean dependencies, commuting choices and action postconditions. The files `driver.json`, `driver.go` or `driver.rs`, `snapshots.txt`, `observations.json`, `graph.json.gz` and `report.json.gz` retain evidence. For Rust, place the indicated module beside the driver as `source.rs` to rebuild it. Frontend property constructors in `properties.py` need bindings for the listed atoms.

### Recheck a change and lift to Lean

```bash
property-scout analyze ../espnow-protocols-rust -o reference
property-scout analyze ../updated-rust --baseline reference --fail-on-change -o comparison
property-scout analyze ../sdde -o escrow
property-scout lean ../sdde escrow -o escrow-proofs
```

A baseline reuses formulas, observation schema and assumptions. For ESP-NOW it compares reliable runs across versions, keeping the separate loss stress test out of that comparison. Inspect `comparison.json.gz` for regressions, lost trigger coverage and inconclusive jobs. Exit status 1 with `--fail-on-change` indicates a changed exercised claim. A lost trigger alone is reported separately. An invalid setup or unsupported model exits 2. A product limit yields status 3. A failing conjecture needs review against intended behavior. For the proof command use Lean 4.36.0 and the exact SDDE version in the [reproduction instructions](evaluation/README.md). The proof bridge currently supports that extraction only.

## Earlier discovery pilot


Generate and test temporal-property candidates for a finite distributed-system model.

- Open [Property-Scout.html](Property-Scout.html) in a browser to explore the review budget, assumptions and failure traces offline. Start with the Raft example to see why a larger set of formulas can miss a changed commitment.
- Read [Property-Scout.pdf](Property-Scout.pdf) for the five-page study. The results distinguish development experiments from exploratory follow-up checks.
- Apply [the discovery workflow](docs/discovery.md) as a reusable prompt and review protocol for a coding agent. See [the method](docs/method.md) for the compiler, the filters and their limitations.

The standalone companion uses [Stateright Frontends](https://github.com/ANRGUSC/stateright-frontends) and [Stateright-TL](https://github.com/ANRGUSC/stateright-tl) unchanged. Python handles generation, instrumentation and ranking. The Rust backend decides universal properties. No language model, language-specific parser, online API or package installation is required for discovery once the engines and Python are present.

## Run a first experiment

Use Linux, Python 3.11 or newer, Git, Make and Rust 1.90 with Cargo. The pilot used Python 3.12, Rust 1.90 and Go 1.24.6. Run these commands from this directory. Existing checkouts may be selected with `SR_HOME`. The commands below clone a fresh sibling.

```bash
git clone https://github.com/ANRGUSC/stateright-frontends.git ../stateright-frontends
export SR_HOME="$(cd ../stateright-frontends && pwd)"
git -C "$SR_HOME" checkout 94417d7d7a6c2ba6d3488f12ac5584562983e4d9
make -C "$SR_HOME" engines
export PATH="$SR_HOME/engine/target/release:$SR_HOME/engine-upstream/target/release:$PATH"
python3 -m scout mine results/graphs/repair.json.gz --html repair.html -o repair.json
python3 -m scout diff repair.json results/graphs/repair-repair-fault.json.gz -o changes.json
python3 -m scout emit repair.json -o generated.py
python3 -m examples.identity
```

In the retry example the second ranked query bounds the number of application effects. The changed receiver can apply the write twice. The identity example shows a pass for the unkeyed response, a failure for request A, and a pass for B. Exported Python expects a dictionary of the actual `sr.atom` and `sr.step` objects bound to your frontend. It produces a list passed to `model.check(*properties(atoms))`. [controls.py](controls.py) executes 105 exported properties this way.

## Use a different codebase

1. Run `python3 -m scout scan /path/to/project -o inventory.json`. Inspect source anchors, identity, guards, scheduling, observer-visible effects and requirements. This lexical index never executes the project. It may miss aliases, generated code and dynamic dispatch.
2. Start from a trusted finite harness. If one is missing, follow [the discovery workflow](docs/discovery.md). Establish deterministic replay and stable, complete equality keys. A repository alone usually leaves the environment, observation semantics and finite bounds unspecified.
3. Record any frontend in comparison mode with `SR_RECORD`. The following command uses the shipped Python example. Give each recording a new filename.

```bash
SR_RECORD=clean.json python3 "$SR_HOME/python/lab.py" commit both 0
SR_RECORD=changed.json python3 "$SR_HOME/python/lab.py" commit both 1
python3 -m scout prepare clean.json --source "$SR_HOME/python" -o prepared.json
python3 -m scout mine prepared.json --ranking contrast --html checks.html -o checks.json
```

The default importer includes existing proposition names and groups identical action strings. For a genuine discovery study, withhold author-written outcomes and predicates encoding the target. Keep the observation schema identical across graphs, including when a label disappears. The next example ignores all stock atoms, retains only selected event classes, and freezes their regular expressions. Run it with the recordings from above.

```bash
python3 -m scout mine clean.json --bindings examples/commit-bindings.json --ranking contrast --html action.html -o action.json
python3 -m scout diff action.json changed.json --bindings examples/commit-bindings.json -o change.json
python3 -m scout compare clean.json changed.json --bindings examples/commit-bindings.json -o comparison.json
```

A binding file has `keep` mapping wire node indices to observation names and `action_groups` mapping names to full-match Python regexes. Use trusted patterns. A single edge can have several tags. Inspect the request node list before transferring a binding mapping to a new harness. Raw action text is display metadata. Predicates on labels must be explicitly bound. `compare` gives a sufficient equivalence certificate when an ordered pairing succeeds. A failed pairing is inconclusive about semantic equivalence and can result from a different edge order.

4. Edit the second element of the prepared JSON pair. Supply role hints, explicit object keys, service classes and meaningful scope windows. Alternatively set `--profile profile.json` to a profile object. The default uses role ranking for a supplied profile and contrast ranking for a bare recording. `--ranking role` and `--ranking contrast` select explicitly. A prepared lexical profile needs review. `--source` adds possible source locations to the JSON, without asserting their correctness.
5. Run `mine` again. Examine both the review queue and high-priority counterexamples. `--top` defaults to ten. The complete JSON contains all checked cards, screening reasons, non-vacuity tests, counterexamples under weaker assumptions and supplemental relation results. `diff` rechecks the passing baseline formulas and supplemental relations at their original assumptions. It refuses a changed atom vocabulary or completion mode. It never infers a new fairness policy on a failing model.
6. Treat the output as hypotheses. Ask a maintainer to confirm the observer, key, lifetime, external intent and service contract. An accepted failure needs investigation. The ranking alone cannot justify changing the implementation or weakening a property.

### Profile example

```json
{
  "roles":{"issued7":"start","stored7":"evidence","ack7":"effect","crash":"fault","restart":"restore","deliver7":"service"},
  "keys":{"issued7":"7","stored7":"7","ack7":"7","crash":"*","restart":"*","deliver7":"7"},
  "windows":[["crash","restart"]],
  "fair":["deliver7"],
  "sources":["Specify a pinned file, symbol and external intent here."],
  "extra":[{"family":"bounded","args":["ack7"],"limit":2}]
}
```

Supported roles are `start, evidence, outcome, effect, peer, durable, contract, hazard, fault, restore, service, idle, event, state`. Use peer for mutually exclusive decisions, durable for commitments expected to survive restart. Wildcards and absent keys allow joins across observations. Assign a single composite key per coherent domain. Use separate models or views for genuinely different joins. The identity example is intentionally stricter. The miner does not parse or quantify arbitrary payloads.

### Inputs and limits

A `scout/1` graph contains `initial` state IDs, `mode` (Terminal or Tlc), an `atoms` name-to-kind map (state or step), and a dense `rows` array. Each row has `truth` for state atom names and `actions` with `name`, `to` and `truth` for real step atom names. Graphs must contain exactly the reachable states. The standard recording importer checks completeness, both source reports and old trace semantics. For a hand-built graph, the producer remains responsible for including every legal transition. See [the Python builder](scout/adapters.py), [the Rust wrappers](examples/export.rs) and [the Go overlay](examples/raft.py).

A product limit is inconclusive. Engine termination, malformed replies and graph truncation abort the run. Default limits are 1,500 candidates, 100,000 product nodes and 500,000 product edges per temporal job, and 90 seconds per batch. Work is split into batches of 750 unique formulas. Stage paths, constrained paths and guessed windows have explicit generation limits in [miner.py](scout/miner.py). For large models start with fewer than 15 public observations and add targeted scope pairs. The active observation ceiling is 80. The builder defaults to 10,000 reachable states. No guarantees are made for arbitrary untrusted programs or huge graphs. Review recordings before sharing them.

## Reproduce the study

```bash
bash reproduce.sh frozen
```

This uses the shipped complete graphs, reruns the Rust engines, the interval and ranking tests, the transfer benchmark and the extensions, then compares fresh results with the saved digests. Outputs go under `rerun/`. Presentation files are derived from the fixed study, so rebuild the pilot HTML only for that study.

For a source rerun also clone the following repositories alongside this folder and check out the recorded revisions. Use Go 1.23 or newer. Set `SCOUT_REPOS` to the absolute parent of the checkouts when they are elsewhere. Source mode checks all four pinned revisions and refuses tracked edits.

| Repository | Revision |
|---|---|
| [stateright-frontends](https://github.com/ANRGUSC/stateright-frontends/tree/94417d7d7a6c2ba6d3488f12ac5584562983e4d9) | 94417d7d7a6c2ba6d3488f12ac5584562983e4d9 |
| [stateright-tl](https://github.com/ANRGUSC/stateright-tl/tree/0dd29efec94915701699186725b6426235737f91) | 0dd29efec94915701699186725b6426235737f91 |
| [espnow-protocols-rust](https://github.com/ANRGUSC/espnow-protocols-rust/tree/f54dda2aa9d5f9e83ceffd600c61083a43621aaf) | f54dda2aa9d5f9e83ceffd600c61083a43621aaf |
| [sdde](https://github.com/ANRGUSC/sdde/tree/a209f15ee157b230966ea9afb201d1064857aca8) | a209f15ee157b230966ea9afb201d1064857aca8 |

```bash
bash reproduce.sh source
```

For optional six-language portability also install the frontends' C, C++, Go, Java, Python and Node prerequisites. Set `SCOUT_PORTABLE=1` for the full run, or use `make -C "$SR_HOME" labs` then `python3 portability.py`. The Java run here used JDK 21 with source and target 17. The upstream make target uses a full JDK supporting release 17. Both require Gson. No third-party source checkout or compiled checker is bundled.

Rendering the optional research note with `python3 research_note.py` needs ReportLab and the four font paths listed at the top of that script under `SCOUT_FONT_DIR`. These dependencies are only used to regenerate the PDF.

## Evidence guide

- [Review worksheet](results/review.csv) contains 105 unadjudicated cards for blinded maintainer review.
- [Pilot](results/summary.json), [ranking hashes](results/freeze.json), [contrast ranks](results/stress-freeze.json) and [paired mutation scores](results/stress.json) keep reports separate from selection. Case-level hashes are deterministic. Timings are illustrative.
- `results/graphs` stores reference and variant graph/profile pairs. `results/typed` and `results/auto` contain complete gzipped JSON audit trails. Each reference file contains candidate cards. Each variant file maps card IDs to new verdicts. IDs are local to a model, so use the model name with the ID.
- [Transfer results](results/native.json), [follow-up relations](results/relations-freeze.json), [their outcomes](results/relations.json), [six-client evidence](results/portable.json), [controls](results/controls.json), [semantic tests](results/validation.json).
- [Raft narrow observations](results/thin-comparison.json) include the 494 matched pairs. [Enriched comparison](results/raft-comparison.json) contains the first mismatch. `results/records` includes the three original Go recordings. They include author's queries for independent validation, which are withheld from candidate generation except for the explicitly selected raw observations.
- A failure count on synthetic mutations measures discrimination. It does not estimate the probability of finding a real defect. No source repository was changed by the delivered companion.

## License

Property Scout is distributed under the [BSD 3-Clause License](LICENSE). Third-party materials in the evaluation files retain their original licenses.

## Contributing

We welcome contributions, including AI-assisted work. See [CONTRIBUTING.md](CONTRIBUTING.md) for project-specific starting points and review guidelines.

For a reviewed component and explicit requirements, see the [requirements-first campaign workflow](docs/campaign.md).
