# Cross-Comparison: Property Scout vs. Official Jepsen Bug Classes

*Evaluating what types of formal testing Property Scout performs—separating its automated CLI/miner from its reusable agent discovery workflow—against the bug taxonomy in [jepsen-bug-taxonomy.md](jepsen-bug-taxonomy.md).*

---

> This comparison describes [Property Scout at ab75148](https://github.com/ANRGUSC/property-scout/tree/ab75148e733707f9dd5325bf62017e5e6bd5c243). Coverage refers to modeled behaviors and available checks. The study did not replay the Jepsen reports or measure detection rates on those systems.

## 1. Executive Summary & Paradigm Contrast

**Property Scout** and **Jepsen** sit at complementary poles of distributed-systems verification:

| Dimension | Jepsen (Empirical Black-Box Fault Injection) | Property Scout — Automated CLI (`scout/`) | Property Scout — Agent Workflow (`docs/discovery.md` + Custom Harness) |
|---|---|---|---|
| **Verification Paradigm** | Black-box runtime execution of full cluster binaries under concurrent workloads and adversarial nemeses | White-box bounded finite-state model checking & automated temporal property discovery via **Stateright-TL** | Human/agent-guided specification design, custom finite harness authoring, and exhaustive LTL model checking |
| **Formalism** | History oracles: Linearizability (`Knossos`/`Porcupine`), Adya DSG cycle detection (`Elle`), domain invariants (bank, set, lock, queue) | Propositional **Universal LTL** (14 families across 5 scopes plus 3 global-only families, totaling 73 cells), exact 2-input Boolean dependencies, commuting diamonds, action postconditions, ordered bisimulation; pinned **Lean 4** inductive proofs | Same LTL engine + arbitrary custom state/step predicates, ghost state, multi-identity keys, and manual reachability/availability checks |
| **Completeness vs. Fidelity** | High real-world fidelity (real OS, kernel page cache, network, clocks, SQL/client glue); **incomplete** (cannot prove absence of bugs) | **Exhaustive** within the generated finite graph (up to 10,000 states, 80 atoms, 100k product nodes); low environment fidelity outside 3 narrow templates | Exhaustive within a custom bounded model; fidelity scales with engineer/agent harness design, still bounded by finite state caps |
| **Primary Strength** | Exposing emergent real-world failures across consensus, isolation, storage, clocks, client libraries, and defaults | Automated regression diffing (`--baseline`), vacuity-checked specification mining, exhaustive interleaving on small protocol kernels, unbounded-time Lean proofs (SDDE) | Catching subtle semantic & quorum bugs in protocol kernels (18/18 planted mutations in [evaluation/README.md](../evaluation/README.md) vs. 8/18 unattended shortlist) |

### Bottom Line
- **Where Property Scout is strong (and surpasses Jepsen):** Exhaustive protocol-interleaving verification within small bounded models, automated LTL property discovery with vacuity/exercise witnesses, minimal fairness attribution, scheduler-freedom / commuting-diamond detection, exact regression diffing, and machine-checked unbounded-time invariants (currently SDDE-only).
- **What is structurally or currently missing relative to Jepsen:**
  1. **Transactional & real-time history oracles** (linearizability, strict serializability, Adya/Elle isolation anomalies `G0`/`G1a–c`/`G-single`/`G2-item`/`G2`/`P4`/`Long Fork`/`MAV`).
  2. **Realistic distributed nemeses** (asymmetric partitions, clock skew/drift, `SIGSTOP` process pauses / lease expiry, `LazyFS` un-fsynced page-cache crashes, minority storage bitflips, active membership reconfiguration, shard migration, rolling upgrades, Byzantine faults).
  3. **Full-stack & glue-layer coverage** (only 3 narrow transition APIs are auto-discovered; client libraries like `jetcd`, SQL/query engines, WAL/disk engines, panics/segfaults, and unsafe default configurations lie outside scope).
  4. **Branching-time recoverability (`CTL`), quantitative/latency properties, and unbounded multi-key/multi-transaction concurrency.**

---

## 2. Inventory of What Property Scout Actually Tests

To make the comparison precise, we separate **Tier 1 (Automated Tool)** from **Tier 2 (Workflow-Guided / Agent-Assisted)**.

### Tier 1: Automated Property Scout (`scout/` + `docs/method.md`)

1. **Syntactic API Discovery & Bounded Driver Generation** ([`scout/generate.py`](../scout/generate.py)):
   - **Go `RawNode` (`rawnode`)**: Recognizes etcd-style Raft `RawNode` (`Campaign`, `Step`, `Propose`, `Ready`, `HasReady`, `Advance`, `BasicStatus`, `Tick`). Generates [`raft.go.in`](../scout/templates/raft.go.in): **3 nodes**, **1 write (`"A"`)**, **36 fixed schedules** (3 leaders × 4 symmetric single-node cuts × 3 restarts), deterministic FIFO message drain between actions, in-memory `MemoryStorage`, optional `--storage-fault` rewriting `A -> X` on restart.
   - **Rust `prepare-vote` (`prepare-vote`)**: Recognizes ESP-NOW-style 2PC (`on_frame`, `on_timer`, `prepare_frame`, `vote_frame`, `decision_frame`, `State`, 2–5 peers). Generates [`network.rs.in`](../scout/templates/network.rs.in): **1 transaction**, all willingness assignments, **arbitrary delivery order**, single outstanding packet per type per peer, plus a separate `loss` scenario dropping final decision messages.
   - **Rust `reducer` (`reducer`)**: Recognizes pure `pub fn f([flag: bool,] state: S, action: A) -> Option<S>` with flat public scalar fields (`bool`, integer, `Option<bool>`) and unit-variant action enums. Enumerates all reachable states from `Default` (capped at 10,000 states in [`export.rs.in`](../scout/templates/export.rs.in) and 42 non-default scalar predicates in [`generate.py`](../scout/generate.py)).
2. **Temporal Property Mining & Exhaustive LTL Verification** ([`scout/patterns.py`](../scout/patterns.py), [`scout/miner.py`](../scout/miner.py), [`scout/engine.py`](../scout/engine.py)):
   - **17 property families** across **5 scopes** (`global`, `before`, `after`, `between`, `after-until`, 73 cells total):
     - Safety: `absence`, `universality`, `bounded(p, 1..8)`, `exclusion`, `guard`, `precedence`, `precedence21`, `precedence12`, `stability` (`G(p → X G p)`).
     - Liveness / Progress: `existence`, `response`, `response12`, `response21`, `constrained` (response forbidding `z`), `constrained12`, `recurrence` (`G F p`), `stabilization` (`F G p`).
   - **Vacuity & exercise screening**: Verifies an explicit activation witness (and delayed-response witness for `response`/`constrained`) on the same path, screening out constant guards, missing exclusion alternatives, and unexercised triggers.
   - **Fairness attribution**: Evaluates progress claims under `none`, `weak`, and `strong` fairness over declared step classes, recording the weakest sufficient assumption and preserving counterexample lassos under weaker assumptions.
   - **Unsupervised contrast ranking** ([`scout/contrast.py`](../scout/contrast.py)): Applies up to 4,000 synthetic edits (`halt`, `repeat action`, `hide action`, `skip position`, `flip state`) across up to 80 stems (horizon 20) to prioritize formulas sensitive to behavioral perturbations.
3. **Relational & Structural Analyses** ([`scout/relations.py`](../scout/relations.py), [`scout/workflow.py`](../scout/workflow.py), [`scout/compare.py`](../scout/compare.py)):
   - **Exact Boolean dependencies**: `G(c ↔ (a ∧ b))` across distinct field stems where all 4 truth combinations occur.
   - **Scheduler freedom / commuting diamonds**: `G(rule → enabled(a) ∧ enabled(b))` for pairs `(a, b)` that commute to an identical successor state.
   - **Action postconditions**: `G(action → X(x))` or `G(action → X(¬x))` for actions that genuinely mutate state facts.
   - **Observational bisimulation (`compare`)**: Constructs a label-preserving ordered bisimulation between two graphs.
   - **Baseline regression diffing (`--baseline`, `diff`)**: Rechecks frozen formulas and relations at original assumptions and reports regressions, lost trigger exposure, and inconclusive product-limit hits.
4. **Machine-Checked Inductive Proof Bridge (`lean`)** ([`scout/lean.py`](../scout/lean.py)):
   - Lifts verified local `G(...)` state/step relations into kernel-checked **Lean 4.36.0** theorems over arbitrary-length executions (`∀ i : Nat`) by proving inductive closure of the finite reachable region. Currently hard-pinned by SHA-256 exclusively to `sdde`'s `kernel.rs` + Aeneas translation.

### Tier 2: Workflow-Guided / Agent-Assisted (`docs/discovery.md`)

[`docs/discovery.md`](../docs/discovery.md) is a reusable 6-stage verification prompt/protocol for a coding agent or human reviewer using Property Scout + Stateright Frontends:
1. Establish independent target, citations, and lexical scan (`scout scan`).
2. Design an observation contract separating enqueue/transmit, receipt/delivery, ack/success, volatile/durable, and local/global decision; choose composite join keys (e.g., `(term, index)`, `(origin, sequence, incarnation, receiver)`), use two concurrent identities, add bounded ghost state.
3. Build a custom deterministic finite harness enumerating successors across clean delivery, reorder, duplicate, loss, crash before/after durable ack, healing & persistent partitions, late join, and overlapping operations.
4. Fill a **13-concern property coverage table**: No fabrication, Single application, Agreement, Validity, Causal order, Completion, Recovery, Stability, Starvation, Failure windows, Resources, Scheduler freedom, Data integrity—plus explicit positive feasibility witnesses.
5. Audit assumptions, fairness, and counterexamples; verify both `Terminal` and `Tlc` completion modes.
6. Freeze hashes, test against variants and valid alternate implementations, and conduct blinded maintainer review.

---

## 3. Master Cross-Comparison Matrix

**Legend:**
- **Covered** — Directly and faithfully checked.
- **Partial** — Expressible/detectable for restricted cases (e.g., single-key or fixed bounded scenario) with major caveats.
- **Workflow-Only** — Not done by the automated CLI; possible only if a human/agent writes a custom harness + ghost observations per `docs/discovery.md`.
- **Missing** — Neither automated nor meaningfully addressed in `docs/discovery.md` (or structurally outside universal propositional LTL / finite-state kernel checking).

### Table A: Jepsen Observable Violation Classes vs. Property Scout

| Jepsen Violation Class | Automated CLI (`scout/`) | Workflow-Guided (`docs/discovery.md` + Custom Harness) | Gap Analysis & Evidence in Codebase |
|---|---|---|---|
| **1a. Non-Linearizable / Stale Reads** | **Missing** | **Partial** | Automated `raft.go.in` never models client read requests or concurrent read/write intervals—only internal commit/apply indices of one write `"A"`. Propositional LTL has no built-in linearizability oracle; a custom harness can encode a 2-op stale-read check via ghost state, but not general Knossos/Porcupine history checking. |
| **1b. Impossible / Retrocausal Values** | **Partial** (`unexpectedCommittedValue`) | **Partial** | `raft.go.in` explicitly checks if any non-`"A"` payload is committed (`unexpectedCommittedValue`), and `discovery.md` has a "No fabrication" (`precedence`) row. However, this checks payload fabrication, not general causal/temporal read-before-write over arbitrary histories. |
| **1c. Session & Causal Ordering (RYOW, Monotonic Reads/Writes)** | **Missing** | **Partial** | Neither automated driver models multi-operation client sessions. `discovery.md` covers 2→1 causal precedence for protocol stages (`precedence21`), not multi-op client session monotonicity across shards/replicas. |
| **1d. Split-Brain / Conflicting Leaders or Decisions** | **Covered** (`multipleLeaders`, `conflictingReports`, `exclusion`) | **Covered** | Directly modeled in `raft.go.in` (`multipleLeaders`), `network.rs.in` (`conflictingReports`, `commit`/`abort` `peer` exclusion), and `discovery.md` ("Agreement"). Caveat: `raft.go.in` only runs 1 campaign, so election split-brain is barely exercised automatically! |
| **2a. Adya Cycles (`G0`, `G1a`, `G1b`, `G1c`)** | **Missing** | **Missing / Partial** | No transactional workload, no multi-key concurrency, no DSG cycle detector (`Elle`). Only single-transaction 2PC (`network.rs.in`) is auto-modeled, where `unanimityViolation` / `prematureDecision` test commit rules, not concurrent transaction isolation (`G1a`/`G1b`/`G1c`). |
| **2b. Snapshot Isolation & Serializability (`G-single`, `P4`, `G2-item`, `G2`, `Long Fork`, `MAV`)** | **Missing** | **Missing** | Completely absent from both `scout/` and `docs/discovery.md`. Detecting anti-dependency (`rw`) cycles or Long Fork across concurrent multi-key transactions requires relational history analysis over ≥2–3 concurrent transactions and ≥2 keys—neither prompted by `discovery.md` nor expressible cleanly in Scout's property templates. |
| **2c. Intra-Transaction Internal Consistency** | **Missing** | **Partial** | Not modeled automatically; could be tested via custom assertions in a reducer harness, not prompted in `discovery.md`. |
| **3a. Acknowledged Write Loss / Rollback** | **Covered (narrow)** (`stability` on `durable` atoms) | **Covered** | `raft.go.in` tags `committedA_*` as `durable` and mines `stability` (`G(p → X G p)`), catching `--storage-fault` (`A -> X`) and data-rewrite mutations. `discovery.md` explicitly checks durability across crash/restart ("Recovery", "Stability"). Caveat: auto-Raft only tests 1 write, 1 restart, no election takeover after partition! |
| **3b. Un-fsynced Page-Cache Amnesia (`LazyFS` / Power Loss)** | **Missing** | **Workflow-Only (Partial)** | `raft.go.in` uses in-memory `MemoryStorage` and synchronously applies `Append` + `SetHardState` before `Advance`. `discovery.md` mentions separating "volatile writes from durable acceptance" and "crash before and after durable acknowledgement", which helps conceptually, but no automated driver or template models buffered page cache / deferred `fsync`. |
| **3c. Silent Bitflip / Minority Storage Corruption** | **Partial** (`--storage-fault` on Raft only) | **Workflow-Only** | `--storage-fault` injects one deterministic rewrite (`A -> X`) on restart in `raft.go.in`, but does not test checksum validation, arbitrary file/snapshot truncation, or minority-corrupts-quorum amplification (as in NATS 2.12.1 / TigerBeetle). |
| **3d. Catastrophic Stream / Partition / Table Vanishing** | **Partial** | **Workflow-Only** | Reducers/Raft could detect vanishing state if explicitly observed, but storage-engine metadata/catalog loss is outside pure transition kernels. |
| **4a. Duplicate / Double Application** | **Covered** (`bounded(p, 1)`) | **Covered** | Explicitly supported by `bounded(p, n)` (`1 ≤ n ≤ 8`) in `patterns.py` (prioritized for `effect` role, demonstrated on `repair` retry model in `README.md`) and "Single application" in `discovery.md`. However, *automated* drivers (`raft.go.in`, `network.rs.in`) don't inject client/internal retries of ambiguous requests (`jetcd`, `TiDB`, `CockroachDB`). |
| **4b. Broken Mutual Exclusion / Unsafe Locks (Stale Leases)** | **Partial** (`exclusion`) | **Workflow-Only** | `exclusion` checks instantaneous mutual exclusion of state atoms (`G ¬(a ∧ b)`), and `mutex` is a pilot model. However, **lease-expiry + process-pause** races without fencing tokens (etcd 3.4.3) are neither auto-modeled nor mentioned in `discovery.md`. |
| **4c. Fabricated / Phantom Completions** | **Covered** (`precedence`, `guard`, `unanimityViolation`) | **Covered** | `precedence(start, effect)` and `guard(effect, evidence)` directly catch fabricated completions (e.g., Orkes workflow completing without executing, or 2PC committing without all Yes votes). |
| **5a. Deadlocks, Infinite Loops & Permanent Wedges** | **Partial** (`response`, `existence`, `stabilization`) | **Covered (within finite model)** | Liveness families (`response`, `existence`, `recurrence`, `stabilization`) catch infinite loops (lassos) and dead ends (`Terminal` stutter failing `F(goal)`). **Critical caveat:** Automated drivers disable fairness (`p["fair"] = []`) and run fixed finite trees (`raft.go.in` has no cycles at all—only 36 acyclic prefixes!), so Raft livelocks/election loops cannot occur in the auto-driver. |
| **5b. Stuck Clients / Consumers / Producers** | **Partial** | **Workflow-Only** | Catchable via keyed `response` (`G(request → F ack)`) if client state machines are modeled in the harness; absent from auto-drivers. |
| **5c. Performance / Latency Cliffs & Resource Leaks** | **Missing** | **Missing** | Explicitly out of scope (`method.md`: "No probability, real-time deadline or unbounded quantifier is inferred"). `discovery.md` "Resources" counts discrete bounded attempts/credits, not latency or runtime degradation. |
| **6a. Query, Predicate, Type & DDL/Schema Bugs** | **Missing** | **Missing** | Completely outside protocol-kernel verification (e.g., ParticleDB's 96 SQL/type bugs, TigerBeetle's multi-predicate query bug, YugaByte/TiDB DDL races). |
| **6b. Process Crashes, Panics, Segfaults, Memory Corruption** | **Partial (Unintended Abort)** | **Partial** | Rust drivers compile with `-C overflow-checks=yes` and Go drivers call `must(err)` / `panic(...)`. While a panic halts driver generation (even catching ESP-NOW's `flip-decision` via `assert_eq!` in `evaluation/README.md`), panics are treated as **harness aborts**, not modeled formal failures—and C/C++/Rust FFI/allocator/upgrade crashes in full binaries are never exercised. |
| **7. Unsafe Defaults & Documentation/Contract Mismatches** | **Missing** | **Partial (Section 1 & 6)** | Automated CLI builds synthetic minimal configs (e.g. `raft.go.in` hardcodes `MemoryStorage` and `ElectionTick: 10`), completely bypassing real production default configs (`fsync`, read/write concerns, retry flags). `discovery.md` Section 1 ("pin flags", "record separate citations for public intent, actual code") partially addresses spec-vs-code drift, but does not audit default deployment configurations. |

---

### Table B: Jepsen Fault & Nemesis Triggers vs. Property Scout

| Jepsen Fault / Nemesis Class | Automated CLI (`scout/`) | Workflow-Guided (`docs/discovery.md`) | Notes & Specific Limitations |
|---|---|---|---|
| **0. Clean Concurrency (No Faults)** | **Partial** (2PC & reducer interleavings; Raft has only 1 write) | **Covered** | Exhaustive interleaving for 2PC and single-state reducers; **weak** for auto-Raft (deterministic FIFO, 1 write, 0 concurrent clients). |
| **1a. Symmetric Network Partitions** | **Partial** (`raft.go.in` single-node cut only) | **Covered** | `raft.go.in` isolates 1 of 3 nodes (`blocked`), heals, ticks 3×. Never tests minority-leader continuing to accept proposals while majority elects a new leader! |
| **1b. Asymmetric (One-Way) Partitions** | **Missing** | **Missing** | `raft.go.in` blocks both directions (`m.From != s.blocked && m.To != s.blocked`). `docs/discovery.md` mentions "partitions that heal, partitions that persist" but **never mentions asymmetric/one-way partitions**. |
| **1c. Packet Reorder / Duplicate / Partial Loss** | **Partial** (`network.rs.in` only) | **Covered** | `network.rs.in` explores arbitrary delivery order + optional final-decision loss (no duplication, no prepare/vote loss). `raft.go.in` uses deterministic FIFO drain with **zero** reordering, duplication, or partial packet loss! |
| **2. Process Crash & Restart** | **Partial** (`raft.go.in` 1 reboot) | **Covered** | `raft.go.in` reboots 1 node at the very end after healing & ticks (never mid-election, mid-replication, or repeated crashes). `network.rs.in` models no crashes. |
| **3. Process Pauses (`SIGSTOP` / GC / Lease Expiry)** | **Missing** | **Missing** | Completely absent from both `scout/` and `docs/discovery.md`. No modeling of frozen nodes waking up with stale leases/leadership. |
| **4. Clock Skew & Wall-Clock Jumps** | **Missing** | **Missing** | Explicitly outside Property Scout's untimed LTL semantics (`method.md`). Not listed in `docs/discovery.md`. |
| **5. Storage / Filesystem Faults (`LazyFS`, Bitflips, Truncation)** | **Minimal** (`--storage-fault` single `A→X` rewrite in Raft) | **Partial** (volatile vs. durable ack) | No un-fsynced crash amnesia model, no checksum/bitflip/truncation fault injection, no torn writes. |
| **6. Dynamic Membership, Shard Migration & Rolling Upgrades** | **Missing** | **Minimal** ("late join" mentioned once) | Static 3-node Raft and static 2–5 peer 2PC. Note: `examples/raft.py` had a *manual* pilot for mixed-version Raft v3.5→v3.6 migration, but nothing automated, and `docs/discovery.md` lacks checklists for active reconfiguration, tablet migration, or rolling upgrades. |
| **7. Byzantine / Equivocating Faults** | **Missing** | **Missing** | All templates and `docs/discovery.md` assume crash-stop / crash-recovery honest nodes. |

---

## 4. What Property Scout Covers Well (and Where It Surpasses Jepsen)

Despite the gaps above, Property Scout provides formal capabilities that Jepsen's empirical testing fundamentally cannot:

1. **Exhaustive Interleaving Guarantees (Zero Flakiness Within Bounds):**
   - A complete search checks the selected properties over all executions admitted by the finite model under the chosen fairness assumptions. A rare reordering can expose a violation only if the driver permits it, the observations reveal it and a checked property rules it out. A search that hits a resource limit can remain inconclusive.
2. **Automated Temporal Specification Discovery & Vacuity Protection:**
   - Jepsen users select or implement history checkers such as Knossos or Elle. Property Scout automatically proposes, compiles, and verifies hundreds of candidate Dwyer PSP LTL properties ([`scout/miner.py`](../scout/miner.py)), rejects vacuously true formulas via explicit activation and delayed-response witnesses, and ranks candidates by sensitivity to synthetic behavioral edits ([`scout/contrast.py`](../scout/contrast.py)).
3. **Minimal Fairness Diagnosis:**
   - Distinguishing safety failures from scheduling/liveness failures is notoriously tricky in Jepsen. Property Scout automatically tests `none` → `weak` → `strong` fairness and attaches the exact counterexample lasso showing why weaker service assumptions fail ([`scout/miner.py`](../scout/miner.py#L175-L295)).
4. **Structural Properties Jepsen Does Not Check:**
   - **Scheduler Freedom (Commuting Diamonds)** ([`scout/relations.py`](../scout/relations.py#L78-L128)): Detects when an implementation accidentally serializes or disables legal concurrent choices (e.g., an overly strict guard or quorum rule that preserves safety while silently breaking availability/concurrency—such as `disable-buyer` in SDDE or `strict-quorum` in Raft).
   - **Exact Boolean Dependencies & Action Postconditions** ([`scout/relations.py`](../scout/relations.py#L53-L75), [`scout/workflow.py`](../scout/workflow.py#L16-L47)): Automatically extracts exact conservation/payout/state-mutation equations.
   - **Observational Bisimulation (`compare`)** ([`scout/compare.py`](../scout/compare.py)): Provides a sufficient certificate that two versions/implementations are observationally equivalent across all paths.
5. **Unbounded-Time Machine-Checked Proofs (`lean`):**
   - Jepsen can only test finite runs (minutes/hours). Property Scout's Lean bridge ([`scout/lean.py`](../scout/lean.py)) proves invariants for **all $i \in \mathbb{N}$** (arbitrary execution lengths) with kernel-checked axioms (`propext`, `Quot.sound`), though currently restricted to the pinned SDDE extraction and local `G(...)` state/step formulas.
6. **Frozen Differential Regression Checking (`--baseline`):**
   - Re-verifying every previously passing formula and relation against a modified codebase with identical schema and fairness assumptions (`--fail-on-change`) is fast, deterministic, and catches behavioral regressions before cluster deployment.

---

## 5. Deep Dive: What Is Missing from Property Scout

The gaps fall into three distinct tiers—from easy wins in the prompt/workflow to fundamental architectural boundaries.

### 5.1 Gaps in the Reusable Agent Skill (`docs/discovery.md`)
[`docs/discovery.md`](../docs/discovery.md) is already unusually rigorous for a formal-methods agent prompt (its observation contract, composite join keys, 13-concern coverage table, vacuity checks, and blind-review protocol are major strengths). However, cross-comparing it against Jepsen exposes **seven concrete omissions** in the workflow itself:

1. **No Transactional Isolation or Linearizability Checklist:** The 13-row table in Section 4 covers single-protocol safety/liveness (`precedence`, `bounded`, `exclusion`, `response`, `stability`) well, but has **no rows** for linearizability (real-time invocation/response ordering), session monotonicity (RYOW / monotonic reads), or multi-key isolation anomalies (`G1a/b/c`, `G-single` read skew, `P4` lost updates, `G2-item`/`G2` write skew, `Long Fork`).
2. **Incomplete Fault/Nemesis Checklist (Section 3):** Section 3 lists `reorder, duplicate, loss, crash before and after durable acknowledgement, partitions that heal, partitions that persist, a late join, overlapping operations`. It **omits**:
   - **Asymmetric (one-way) partitions**
   - **Process pauses / stale leases / missing fencing tokens** (e.g., etcd 3.4.3 locks, Aerospike 27s pause)
   - **Clock skew / non-monotonic wall clocks / HLC drift**
   - **Storage corruption / bitflips / file truncation / deferred `fsync` page-cache drops**
   - **Active membership reconfiguration, shard/tablet migration, and mixed-version rolling upgrades**
3. **No Client-Library & Retry-Idempotency Boundary Check:** Jepsen reports (`jetcd`, `TiDB`, `CockroachDB`) repeatedly find safety bugs caused by retrying requests after *ambiguous* outcomes (`info`/timeout). `discovery.md` mentions "retry with a changed term" once in Section 2, but does not systematically test *indeterminate-outcome retries on non-idempotent operations*.
4. **No Default-Configuration vs. Hardened-Configuration Audit:** Section 1 says "Pin the revision, flags...", but does not instruct the agent to explicitly test **out-of-the-box default settings** against **documented guarantees** (which caught major issues in MongoDB, NATS, Galera, TiDB, MySQL, and Kafka).
5. **No Branching-Time Recoverability Prompt:** [`docs/method.md`](../docs/method.md#L11) rightly notes that universal LTL cannot express branching-time `CTL` questions like *"from every reachable fault state, does there exist a path back to recovery (`AG EF recovered`)?"*—yet `discovery.md` does not instruct the agent to run a separate reachability/SCC check for dead-end fault traps.
6. **Limited Guidance on Multi-Term / Multi-Client Concurrency:** Even though Section 2 recommends "two concurrent identities where possible," the workflow doesn't highlight that single-election/single-write consensus harnesses (like Property Scout's own `raft.go.in`) systematically miss split-brain, leader-deposition, stale-read, and concurrent-write bugs (as explicitly seen in [`evaluation/README.md`](../evaluation/README.md#L27) where auto-Raft missed quorum bugs!).
7. **No Explicit Modeling of Crashes/Panics as Fault Outcomes:** Section 3 says "Do not convert errors to dead ends," but doesn't specify how to surface panics/assertions/errors as explicit observable `hazard` states rather than aborting graph generation.

### 5.2 Gaps in the Automated Tool (`scout/` CLI & Templates)

1. **Extremely Narrow Target Surface (`generate.py`):** Only 3 rigid syntactic shapes are supported (`RawNode`, `prepare-vote`, flat scalar Rust `reducer`). Real distributed databases, streaming brokers, lock managers, and client libraries rarely expose a self-contained copyable scalar transition function.
2. **Under-Powered Automated Raft Driver (`raft.go.in`):**
   - Only 36 acyclic schedules, **1 write (`"A"`)**, **1 campaign**, **0 client reads**, **0 message reordering/duplication/partial loss**, **0 asymmetric partitions**, **0 concurrent elections during partition**, **0 mid-replication crashes**, and **in-memory atomic storage**.
   - As [`evaluation/README.md`](../evaluation/README.md#L13-L27) documents, the unattended shortlist scored **8/18** on planted mutations (and **0/6** on SDDE, **4/6** on Raft), missing Raft's `strict-quorum` and `weak-quorum` bugs because eventual convergence after healing still held.
3. **No History/Trace Oracle Plugin Architecture:** Property Scout only checks propositional LTL over state/step atoms plus 3 fixed relational patterns (`dependency`, `choice`, `postcondition`). It has no built-in linearizability checker or transactional DSG (`Elle`-style) checker over trace histories.
4. **Hard Scalability Ceilings:**
   - 10,000 reachable states (`export.rs.in`, `adapters.py`)
   - 80 active observations (`miner.py`), 42 scalar predicates for reducers (`generate.py`)
   - 100,000 product nodes / 500,000 product edges per temporal job (`engine.py`)
   - Multi-key / multi-transaction / multi-term Jepsen scenarios blow past 10,000 states almost immediately unless aggressively symmetry-reduced or abstracted.
5. **Non-Generalizable Lean Bridge (`lean.py`):** Hard-coded SHA-256 hashes and state field layout exclusively for `sdde/model-check/src/kernel.rs`; only lifts local `G(...)` state/step invariants, not temporal liveness or arbitrary distributed protocols.
6. **No CTL / Graph-SCC Recoverability Check:** Cannot automatically verify `AG EF` (no inescapable wedged states after faults heal).

### 5.3 Fundamental Paradigm Boundaries (Unlikely to Be Closed by Bounded Model Checking Alone)
Even with major extensions, certain Jepsen bug classes remain inherently better suited to runtime/simulation cluster testing (Jepsen, FoundationDB/TigerBeetle deterministic simulation, Antithesis):
- **OS / Kernel / Hardware Interaction Bugs:** Real `fsync` / ext4 / XFS / page-cache interactions, real TCP socket behavior, real clock syscall drift, and real file-descriptor/allocator bugs (`Capela`, `NATS` LazyFS, `TigerBeetle` client segfault).
- **Full-Stack Query / Parser / Type / SQL Engine Bugs:** Bugs like ParticleDB's 96 SQL/type anomalies or TigerBeetle's multi-predicate query bug occur in large imperative subsystems with huge input domains that cannot be meaningfully reduced to a 10,000-state finite graph.
- **Unbounded Scale, Compaction, & Runtime Performance Degradation:** Slowdowns after 60 seconds (`Capela`), latency spikes under failure (`TigerBeetle`), memory leaks, and long-running log compaction races.

---

## 6. Actionable Roadmap: Closing the Highest-Leverage Gaps

If the goal is to make Property Scout's skill and tooling cover substantially more of the Jepsen bug surface while preserving formal rigor, these improvements give the highest return on investment:

### Priority 1: Upgrade `docs/discovery.md` (High Impact, Low Effort)
Add four targeted sections/rows to the reusable agent workflow:
1. **Expand the Section 3 Fault Matrix** to explicitly include: asymmetric (one-way) partitions, process pauses / expired leases + fencing tokens, clock skew / HLC drift, un-fsynced page-cache drop (`fsync` boundary), minority storage corruption/bitflips, dynamic membership reconfiguration, shard migration, and indeterminate-outcome client retries.
2. **Add a Consistency & Isolation Sub-Table to Section 4** covering:
   - Single-object linearizability (stale read from deposed leader, concurrent read/write overlap)
   - Session monotonicity (RYOW, monotonic reads)
   - Multi-key transactional isolation (`G1a` aborted read, `G1c` circular flow, `G-single` read skew, `P4` lost update, `G2-item` write skew, `Long Fork`) — noting when to write a custom bounded ghost-state or history oracle rather than forcing propositional LTL.
3. **Add a Default-Config & Contract Audit step** in Section 1: compare out-of-the-box default settings (durability, isolation level, retries) against public documentation claims.
4. **Add a Branching Recoverability & Panic Handling rule** in Section 3/5: check SCC/reachability for `AG EF recovered` (no inescapable fault trap) and map panics/errors to explicit `hazard` states instead of aborting exploration.

### Priority 2: Strengthen Automated Drivers & Fault Injection in `scout/` (High Impact, Medium Effort)
1. **Richer `raft.go.in` Template:**
   - Add a **second concurrent proposal / competing election during partition** (catching minority-commit / weak-quorum / split-brain bugs immediately).
   - Add **client read operations** (checking linearizable vs. stale reads from an isolated former leader).
   - Add **asymmetric cuts**, **packet drop/reorder**, **crash-before-`fsync`** (splitting volatile `MemoryStorage` buffer from flushed `fsync` state), and **mid-partition restart**.
   - Emit **point-in-time quorum observations** (as the successful Arm B3 agent did in [`evaluation/arms/B3/driver.go`](../evaluation/arms/B3/driver.go#L69-L80)) so weak/strict quorum regressions fail immediately rather than being masked by post-heal convergence.
2. **Richer `network.rs.in` Template:**
   - Add **message duplication**, **prepare/vote loss**, **coordinator/participant crash-restart**, and **timeout + retry** scenarios.
   - Convert driver-level `assert_eq!` violations into observable `hazard` state atoms so they produce formal LTL counterexamples instead of crashing the exporter.

### Priority 3: Extend Formal Oracles & Graph Checks in `scout/` (Medium–High Impact, Higher Effort)
1. **Graph-Level Recoverability Check (`AG EF`):** Expose the existing `always_reachable` check through the [upstream Stateright backend in the pinned Frontends revision](https://github.com/ANRGUSC/stateright-frontends/tree/94417d7d7a6c2ba6d3488f12ac5584562983e4d9#what-each-backend-can-establish). The pinned Stateright-TL backend returns `Inconclusive` for this query. The check asks whether some path to recovery exists from each reachable state. It allows executions that never recover.
2. **Trace/History Oracle Hooks:** Support exporting finite execution traces (or bounded trace ensembles) to a linearizability checker (e.g., Porcupine-style interval check) or an `Elle`-style dependency-graph cycle detector for models with concurrent client invocations/responses.
3. **Symmetry Reduction & State-Space Scaling:** Adding canonical symmetry reduction over identical replicas/clients in `adapters.py` / `export.rs.in` could reduce the state count. Measure the savings and check that the symmetry preserves the observations and properties under test.

---

## 7. Summary Verdict

Property Scout is **not a replacement for Jepsen**, and Jepsen is **not a replacement for Property Scout**:
- **Property Scout excels** at exhaustive, deterministic, specification-mined verification of **small finite protocol state machines** (agreement, precedence, bounded single-application, durability of known writes, scheduler freedom, vacuity-free liveness, and frozen regression diffing).
- **Jepsen excels** at uncovering **emergent full-system failures** across real storage/OS/network/clock boundaries, multi-object transactional isolation (`Elle`), linearizability (`Knossos`), client retry libraries, dynamic reconfiguration, and unsafe default configurations.
- **Combining them**—enriching `docs/discovery.md` and `scout/`'s templates with Jepsen's fault taxonomy (asymmetric partitions, `fsync` boundaries, stale-lease pauses, competing elections, ambiguous retries) while keeping Jepsen-style runtime testing for full-stack isolation, storage, and operational behavior—covers dramatically more of the real-world distributed-systems bug space than either approach alone.
