# Taxonomy of Distributed Systems Bugs in Official Jepsen Reports

*A multi-dimensional investigation of bug classes, root-cause mechanisms, fault triggers, and verification oracles across official Jepsen analyses (2013–2026).*

---

## 1. Scope & Methodology

This report synthesizes bug findings from the official [Jepsen analyses catalog](https://jepsen.io/analyses) (34 formal reports spanning RethinkDB 2.1.5 in January 2016 through ParticleDB 1.1.4 in October 2026), together with the foundational earlier Jepsen ("Call Me Maybe") reports published on `aphyr.com` (2013–2015, covering RabbitMQ, Elasticsearch, ZooKeeper, Consul, etcd 0.4.1, Kafka, Cassandra, and MongoDB 2.x), and Jepsen's consistency reference ([jepsen.io/consistency](https://jepsen.io/consistency)).

Jepsen evaluates distributed databases, consensus engines, coordination services, streaming/queue brokers, workflow orchestrators, ledgers, and client libraries as **black-box running clusters** subjected to concurrent client workloads and adversarial fault injectors (**nemeses**). Rather than categorizing bugs along a single flat list, Jepsen findings naturally separate along four orthogonal axes:

1. **Observable Violation Classes** — *What contract or formal property breaks from a client's perspective.*
2. **Root-Cause Mechanisms** — *Why the bug occurs in protocol design, implementation, or configuration.*
3. **Fault & Nemesis Trigger Conditions** — *What environmental conditions are needed to expose the bug.*
4. **Verification Oracles** — *How Jepsen formally or empirically detects the violation.*

```mermaid
flowchart LR
    T["Fault / Nemesis Trigger<br/>(Clean, Partition, Crash, Pause,<br/>Clock Skew, LazyFS, Bitflip, Reconfig)"] --> R["Root-Cause Mechanism<br/>(Protocol Flaw, Storage Gap,<br/>Retry/Lease Bug, Concurrency Race)"]
    R --> V["Observable Violation<br/>(Linearizability, Isolation Cycle,<br/>Data Loss, Duplicate Effect, Liveness)"]
    V --> O["Jepsen Detection Oracle<br/>(Knossos/Porcupine, Elle DSG,<br/>Bank/Set/Queue/Lock/Watch Checkers)"]
```

---

## 2. Axis A: Observable Violation Classes (What Breaks)

### Class 1: Single-Object Consistency & Real-Time Ordering Violations
Violations of single-register, causal, or session-level ordering guarantees.

| Subtype | Description | Representative Official Jepsen Reports |
|---|---|---|
| **Non-Linearizable Reads / Stale Reads** | A read returns a value superseded by an operation that completed before the read began; often caused by reading from an isolated or deposed leader without quorum confirmation. | **etcd 0.4.1** (2014), **Consul** (2014), **VoltDB 6.3** (2016), **Hazelcast 3.8.3** (2017), **Aerospike 3.99.0.3** (2018), **MongoDB 4.2.6** (2020), **MariaDB Galera 12.1.2** (2026) |
| **Impossible / Retrocausal Values** | A client reads a value for a key *before* that value was ever written, or observes state transitions moving backward in time. | **Aerospike 3.99.0.3** (2018, post-partition non-linearizable histories), **MongoDB 4.2.6** (2020, retrocausal transactions) |
| **Session & Causal Ordering Violations** | Failures of Monotonic Reads, Monotonic Writes, Read-Your-Own-Writes (RYOW), or Writes-Follow-Reads across shards, replicas, or migrations. | **MongoDB 3.6.4 / 4.0** (2018, causal consistency across sharded clusters / chunk migration), **Dgraph 1.0.2** (2018, single-client sequential violations), **Radix DLT 1.0-beta.35.1** (2022, per-server monotonicity violations) |
| **Split-Brain / Conflicting Primaries** | Multiple nodes simultaneously act as authoritative leader/primary and accept divergent writes or serve contradictory histories. | **Elasticsearch** (2014), **RabbitMQ** (2014), **Redis-Raft 1b3fbf6** (2020), **NATS 2.12.1** (2025, persistent replica divergence after power loss + delay) |

---

### Class 2: Multi-Object Transactional Isolation Anomalies (Adya / Elle Taxonomy)
Violations of transactional isolation levels (Read Committed, Repeatable Read, Snapshot Isolation, Serializability, Strict Serializability), primarily formalised via Atul Adya's Direct Serialization Graph (DSG) cycles and checked by Jepsen's **Elle** checker.

| Subtype | Formal Definition | Representative Official Jepsen Reports |
|---|---|---|
| **G0 (Dirty Write / Write Cycle)** | A cycle consisting solely of write-write ($ww$) dependencies between concurrent transactions. | Checked across all transactional Jepsen suites (e.g., **ParticleDB 1.1.4**, **Hazelcast 3.8.3**) |
| **G1a (Aborted / Dirty Read)** | A committed transaction reads data written by a transaction that later aborts. | **VoltDB 6.3** (2016), **Hazelcast 3.8.3** (2017), **Redis-Raft 1b3fbf6** (2020), **Redpanda 21.10.1** (2022), **Radix DLT** (2022), **jetcd 0.8.2** (2024) |
| **G1b (Intermediate Read)** | A transaction reads an intermediate version written by another transaction before that writer's final update commits. | **Radix DLT 1.0-beta.35.1** (2022), **ParticleDB 1.1.4** (2026) |
| **G1c (Circular Information Flow)** | A dependency cycle composed of write-write ($ww$) and write-read ($wr$) edges—transactions mutually observe each other's effects in a circle. | **MongoDB 4.2.6** (2020, even under `snapshot` read + `majority` write concern), **Redpanda 21.10.1** (2022), **jetcd 0.8.2** (2024) |
| **G-single / G-SIa / G-SIb (Read Skew & Fractured Reads)** | A DSG cycle containing exactly one anti-dependency ($rw$) edge; a reader observes a fractured view combining pre-commit state of one object and post-commit state of another, violating Snapshot Isolation. | **TiDB 2.1.7** (2019, default auto-retry), **Dgraph 1.0.2 / 1.1.1** (2018/2020), **MongoDB 4.2.6** (2020), **RavenDB 6.0.2** (2024, fractured reads even on healthy single node) |
| **P4 (Lost Update)** | Two concurrent transactions read the same item, compute updates, and write back; one silently overwrites the other without aborting (violating Snapshot Isolation's first-committer-wins rule). | **TiDB 2.1.7** (2019), **MySQL 8.0.34** (2023, default `REPEATABLE READ`), **RavenDB 6.0.2** (2024), **MariaDB Galera 12.1.2** (2026, even without faults), **jetcd 0.8.2** (2024) |
| **G2-item & G2 (Anti-Dependency Cycles / Write Skew)** | Cycles containing two or more anti-dependency ($rw$) edges (on items or predicates), violating Serializability. | **YugaByte DB 1.3.1** (2019, `G2-item` under YSQL Serializable when tservers lost master connectivity), **PostgreSQL 12.3** (2020, `G2-item` implementation bug under `SERIALIZABLE`) |
| **Long Fork & Monotonic Atomic View (MAV) Violations** | Concurrent non-conflicting transactions are observed in incompatible orders by different readers (Long Fork, permitted under Parallel Snapshot Isolation but forbidden by SI), or multi-row updates fail to advance atomically (MAV). | **MySQL 8.0.34** (2023, routine MAV violations under `REPEATABLE READ`), **Amazon RDS for PostgreSQL 17.4** (2025, Long Fork across primary/secondary due to lock vs. WAL ordering) |
| **Internal Intra-Transaction Consistency Violations** | Operations *within a single transaction* violate sequential semantics (e.g., failing to observe an earlier write made in the same transaction, or concurrent evaluation breaking compositional invariants). | **Datomic 1.0.7075** (2024, concurrent intra-transaction evaluation semantics), **ParticleDB 1.1.4** (2026) |
| **Real-Time / Strict Serializability Violations** | Transactions are serializable in some order, but that order contradicts wall-clock real-time precedence (a later transaction fails to observe an earlier committed transaction). | **CockroachDB beta-20160829** (2017, timestamp cache collision; note HLC provides serializability, not strict external consistency under clock skew), **MongoDB 4.2.6** (2020) |

---

### Class 3: Durability, Persistence & Data-Loss Violations
Loss, unintended rollback, or silent corruption of data that the system explicitly acknowledged as committed or durable.

| Subtype | Description | Representative Official Jepsen Reports |
|---|---|---|
| **Acknowledged Write Loss / Rollback** | Writes acknowledged to clients vanish after leader failover, network partition, crash, or even under healthy cluster conditions. | **RabbitMQ** (2014), **Elasticsearch** (2014), **Kafka 0.8** (2013), **MongoDB 3.4.0-rc3 & 4.2.6** (2017/2020), **Hazelcast 3.8.3** (2017), **Aerospike 3.99.0.3** (2018), **Dgraph 1.0.2** (2018), **Redis-Raft 1b3fbf6** (2020, total data loss on failover), **Redpanda 21.10.1** (2022), **Radix DLT** (2022, committed tx overwritten as `FAILED`), **Bufstream 0.1.0** (2024, loss even when healthy), **Capela** (2025), **Orkes Conductor 5.3.2** (2026, acknowledged workflows abandoned/forgotten) |
| **Un-fsynced Page-Cache Amnesia (Power Loss)** | System acknowledges writes before calling `fsync`; sudden power loss or OS crash discards buffered page-cache writes, causing loss or permanent replica divergence. | **NATS 2.12.1** (2025, default 2-minute lazy `sync_interval` exposed via LazyFS), **MariaDB Galera 12.1.2** (2026, default non-flushing config loses committed tx on crash), **Redpanda / Kafka / Tendermint** (documented default fsync deferral tradeoffs) |
| **Silent Corruption & Cascading Bitflip Loss** | Single-bit errors or file truncation on a *minority* of nodes corrupt state silently or poison healthy replicas instead of being rejected by checksums and repaired via quorum. | **NATS 2.12.1** (2025, `.blk`/snapshot corruption on minority triggering cascading loss and split-brain), **Redis-Raft 1b3fbf6** (2020, data corruption). *(Contrast: **TigerBeetle 0.16.11**, 2025, survived bitflips via storage checksums and protocol repair.)* |
| **Catastrophic Entity / Stream / Partition Vanishing** | Entire tables, streams, shards, or workflow records disappear on crash or recovery. | **NATS 2.10.22** (cited in 2025 report: crash wiped entire JetStream stream), **Capela** (2025, partitions sporadically vanishing), **ParticleDB 1.1.4** (2026, invisible/undeletable rows) |

---

### Class 4: Duplicate, Fabricated, Mutual-Exclusion & Phantom Effects
Violations of "at-most-once" application, uniqueness, mutual exclusion, or non-fabrication.

| Subtype | Description | Representative Official Jepsen Reports |
|---|---|---|
| **Duplicate / Double Application** | A single logical transaction or write is applied twice (typically due to non-idempotent internal or client retries). | **CockroachDB beta-20160829** (2017, internal retry double-apply), **Dgraph 1.0.2** (2018, duplicate upserted records), **jetcd 0.8.2** (2024, retrying ambiguous non-idempotent transactions) |
| **Broken Mutual Exclusion / Unsafe Locks** | Two clients simultaneously believe they hold the same distributed lock; caused by missing fencing tokens, unvalidated expired leases, or partition-unsafe lock implementations. | **Hazelcast 3.8.3** (2017, non-exclusive locks, non-unique IDs), **etcd 3.4.3** (2020, lock acquisition bug failing to re-check expired lease after wait + fundamental async lock unsafety without fencing) |
| **Fabricated / Spurious / Resurrected State** | System emits phantom completions, spurious offsets, dropped tables reappearing, or counter drift. | **Cassandra** (2014, counter drift), **Bufstream 0.1.0** (2024, spurious zero offsets), **Orkes Conductor 5.3.2** (2026, workflows marked complete without executing), **ParticleDB 1.1.4** (2026, dropped tables re-emerging distorted) |

---

### Class 5: Liveness, Availability & Progress Failures
System stops making progress, wedges permanently, or violates availability/latency expectations.

| Subtype | Description | Representative Official Jepsen Reports |
|---|---|---|
| **Deadlocks, Infinite Loops & Permanent Wedges** | Nodes enter infinite loops on writes, deadlock on cluster join/recovery, or remain permanently unavailable after a partition heals. | **RabbitMQ** (2014, mirrored queues blocking indefinitely), **Dgraph 1.0.2** (2018, join/recovery deadlocks), **YugaByte DB 1.3.1** (2019, partition recovery/availability issues), **Redis-Raft 1b3fbf6** (2020, infinite loops on writes), **Redpanda 21.10.1** (2022, 3 liveness issues) |
| **Stuck Clients / Consumers / Producers** | Clients hang indefinitely, stop receiving messages/acks, or retry forever without surfacing failure. | **Bufstream 0.1.0** (2024, stuck producers & consumers), **TigerBeetle 0.16.11** (2025, requests retrying forever), **Orkes Conductor 5.3.2** (2026, unexpected task delays) |
| **Severe Performance / Latency Degradation** | System technically preserves safety but degrades catastrophically over runtime or under minor faults. | **Capela** (2025, severe slowdown after ~1 minute), **TigerBeetle 0.16.11** (2025, high latency under single-node failure) |

---

### Class 6: Engine, Query, Language, Schema & Process-Safety Bugs
Non-consensus bugs uncovered by Jepsen's fuzzing and property-based workloads—frequently reproducible on a **single healthy node**.

| Subtype | Description | Representative Official Jepsen Reports |
|---|---|---|
| **Query / Predicate / Filtering Bugs** | Incorrect query evaluation returning missing or bogus rows (e.g., broken multi-predicate queries or `WHERE 4 = 5` returning rows). | **TigerBeetle 0.16.11** (2025, missing results for multi-predicate queries), **ParticleDB 1.1.4** (2026, broken `WHERE` filtering, confused columns) |
| **Type System & Execution Semantics Bugs** | Silent data-type corruption (strings turned into 8-bit integers) or broken control-flow primitives (loops failing to iterate). | **Capela** (2025, 4 language bugs), **ParticleDB 1.1.4** (2026) |
| **DDL & Schema Race Conditions** | Concurrent table/column creation or schema alteration producing corrupted defaults (`NULL` instead of `DEFAULT`) or startup/race failures. | **TiDB 2.1.7** (2019, table creation race), **YugaByte DB 1.3.1** (2019, `DEFAULT` column initialized to `NULL`) |
| **Crashes, Panics, Segfaults & Memory Corruption** | Server or client crashes, upgrade panics, double-borrow errors, or allocator memory corruption under workload or faults. | **Redis-Raft 1b3fbf6** (2020), **Redpanda 21.10.1** (2022), **TigerBeetle 0.16.11** (2025, 7 crashes including client close segfault & server upgrade panics), **Capela** (2025, 14 crashes/panics/memory corruption) |

---

### Class 7: Documentation, Default-Configuration & Semantic Contract Mismatches
Recurring meta-finding across nearly half of all Jepsen reports: the *algorithm* may be sound under strict flags, yet **real users suffer violations because of unsafe defaults or misleading documentation**.

- **Unsafe default durability/consistency flags**: MongoDB (weak default read/write concern), MariaDB Galera 12.1.2 (default non-flushing), NATS 2.12.1 (2-minute lazy fsync), Kafka 0.8 (weak `acks`), TiDB 2.1.7 (auto-retries enabled by default breaking SI).
- **Misnamed SQL isolation levels**: PostgreSQL (`REPEATABLE READ` is Snapshot Isolation) and MySQL (`REPEATABLE READ` is a hybrid permitting MAV violations and lost updates without explicit `FOR UPDATE`).
- **CAP / Availability overclaims**: Marketing linearizable Raft-backed stores (e.g., NATS JetStream, Hazelcast) as simultaneously strongly consistent and partition-available, or advertising distributed locks as safe without fencing tokens (etcd 3.4.3).

---

## 3. Axis B: Root-Cause Mechanisms (Why Bugs Happen)

Analyzing across reports reveals six recurring engineering root causes:

1. **Consensus & Replication Protocol Defects**:
   - Missing Raft leader `no-op` entry on election (**Redis-Raft**).
   - Serving reads from a leader without confirming quorum/lease validity (**etcd 0.4.1**, **Consul**).
   - Homegrown replication algorithms lacking formal quorum proofs (**Aerospike SC**, **MongoDB v0/v1**, **Hazelcast**, **Elasticsearch**).
   - Ordering mismatches between in-memory concurrency control and replicated WAL (**Amazon RDS for PostgreSQL 17.4**).
2. **Dynamic Membership & Data-Migration Races**:
   - Cluster reconfiguration (add/remove/replace node) racing with leader elections or partitions (**RethinkDB 2.2.3**, **Tendermint**, **Dgraph 1.0.2**).
   - Shard/tablet/chunk migration across replication groups breaking cross-shard snapshot or causal invariants (**Dgraph 1.1.1** — 5/5 new safety bugs were in tablet migration; **MongoDB 3.6/4.0** chunk balancer).
3. **Storage & OS Durability Boundary Violations**:
   - Treating `write()` as durable without `fsync()` (**NATS 2.12.1**, **MariaDB Galera 12.1.2**).
   - Missing end-to-end storage checksums or trusting corrupted local files over quorum peers (**NATS 2.12.1**).
   - Non-atomic metadata/state persistence across crashes (**Bufstream 0.1.0**, **Orkes Conductor 5.3.2**).
4. **Retry, Idempotency & Lease-Lifecycle Bugs**:
   - Blindly retrying transactions whose prior attempt returned an ambiguous error/timeout, causing double-apply, lost updates, or isolation cycles (**CockroachDB beta**, **TiDB 2.1.7**, **jetcd 0.8.2**).
   - Failing to revalidate lease liveness after waiting on a lock/watch (**etcd 3.4.3**).
   - Relying on wall clocks or bounded pause assumptions for lease safety (**Aerospike 27s pause**, **Cassandra LWW**).
5. **Timestamp, Clock & Concurrency-Control Bugs**:
   - Timestamp cache collisions assigning identical timestamps to concurrent transactions (**CockroachDB beta**).
   - Subtle SSI (Serializable Snapshot Isolation) conflict-tracking bugs (**PostgreSQL 12.3**, **YugaByte DB 1.3.1**).
   - Mixing snapshot reads with locking reads inconsistently (**MySQL 8.0.34**, **RavenDB 6.0.2**).
6. **Implementation, Glue-Layer & Testing Deficits**:
   - Client library vs. server contract gaps (**jetcd**, **TigerBeetle** client segfault).
   - Query-engine, parser, DDL, and memory-safety bugs unrelated to distribution (**ParticleDB**'s 96 bugs, **Capela**, **TigerBeetle**).

---

## 4. Axis C: Fault & Nemesis Trigger Taxonomy

A striking empirical lesson from official Jepsen reports is that **severe bugs span the entire fault spectrum—from completely healthy single-node runs to exotic multi-fault combinations**:

| Fault / Nemesis Category | Concrete Jepsen Injectors | Bug Classes Typically Exposed |
|---|---|---|
| **0. Healthy / No Faults** | Concurrent clients only (even single-node) | Isolation bugs (G1c, G-single, P4, G2-item, MAV), broken defaults, auto-retry bugs, query/type bugs, acknowledged write loss (**MongoDB 4.2.6**, **PostgreSQL 12.3**, **MySQL 8.0.34**, **RavenDB 6.0.2**, **TiDB 2.1.7**, **Bufstream 0.1.0**, **ParticleDB 1.1.4**) |
| **1. Network Partitions & Packet Faults** | Symmetric majority/minority cuts, **asymmetric (one-way) partitions**, bridge/ring partitions, packet drop, delay, reorder, duplicate | Split-brain, stale reads, lost acknowledged writes, non-linearizability, Raft/Paxos bugs, permanent wedges (**Elasticsearch**, **RabbitMQ**, **Consul**, **Hazelcast**, **Aerospike**, **YugaByte**, **Redpanda**) |
| **2. Process Crashes & Restarts** | `SIGKILL` (abrupt crash), graceful stop/restart, repeated crash loops | Data loss on failover, unrecovered WAL, stream/partition vanishing, leader election bugs, restart panics (**MongoDB**, **Redis-Raft**, **Dgraph**, **MariaDB Galera**, **NATS**, **Orkes Conductor**) |
| **3. Process Pauses (Timing / GC)** | `SIGSTOP` / `SIGCONT` (freezing processes for seconds to minutes) | Stale-leader split-brain, lease expiry races, lock mutual-exclusion violations (**etcd 3.4.3**, **Aerospike 3.99.0.3**, **NATS 2.12.1**) |
| **4. Clock Skew & Drift** | `clock-scrambler`, forward/backward wall-clock jumps, rate drift | HLC/MVCC timestamp anomalies, premature lease expiration, LWW silent update loss (**Cassandra**, **CockroachDB**, **Aerospike**) |
| **5. Filesystem & Disk Faults** | **LazyFS** (dropping un-fsynced page cache on crash), **bitflip** (`bitflip-dir`), file truncation, disk corruption | Un-fsynced write loss, permanent split-brain/replica divergence, cascading corruption from minority node (**NATS 2.12.1**, **MySQL**, **MariaDB Galera**, **TigerBeetle** resilience test) |
| **6. Control-Plane / Operational Mutations** | Dynamic **membership changes** (join/leave/replace), **tablet/shard migration**, **rolling upgrades**, compaction | Reconfiguration split-brain, cross-shard isolation violations, upgrade panics, watch/compaction gaps (**RethinkDB 2.2.3**, **Dgraph 1.1.1**, **MongoDB 3.6/4.0**, **TigerBeetle 0.16.11**, **etcd 3.4.3**) |
| **7. Byzantine / Protocol Faults** | Equivocating validators, malformed/adversarial protocol messages | BFT safety boundaries ($< 1/3$ faulty assumption), ledger divergence (**Tendermint 0.10.2**, **Radix DLT**) |

---

## 5. Axis D: Jepsen Verification Oracles & Workloads

Jepsen catches these bugs using specialized **black-box history checkers** over client-observed operation logs (each operation has an `invoke` timestamp, an `ok`/`fail`/`info` outcome, and return value):

1. **Linearizability Checkers (`Knossos`, `Porcupine`)**: Check whether concurrent single-object register/CAS/set operations admit a sequential linearization respecting real-time (`invoke`/`ok`) precedence.
2. **Transactional Dependency-Graph Checker (`Elle`)**: Uses structured workloads (e.g., **list-append**, **rw-register**) to infer exact $ww$, $wr$, $rw$ (anti-dependency), and real-time/process edges in linear time, directly detecting `G0`, `G1a`, `G1b`, `G1c`, `G-single`, `G-SIa/b`, `G2-item`, `G2`, `P4`, `Long Fork`, and `Internal` anomalies.
3. **Domain-Specific Invariant Checkers**:
   - **Bank workload**: Sum of account balances must remain constant across concurrent transfers (catches lost updates, read skew, non-atomic snapshots, negative balances).
   - **Set / Unique-ID workload**: Every acknowledged insert must appear in final reads; generated IDs must be globally unique (catches data loss, duplicate IDs).
   - **Queue / Stream / Log workloads**: Offset monotonicity, no lost acknowledged messages, no spurious offsets, consumer-group progress (used in **Kafka**, **Redpanda**, **Bufstream**, **NATS**).
   - **Lock / Mutual Exclusion workload**: No two clients hold a lock concurrently in real time (used in **etcd 3.4.3**, **Hazelcast**).
   - **Watch / Workflow workloads**: Delivery order of key mutations; workflow execution completeness and no phantom completions (**etcd**, **Orkes Conductor**).
4. **Crash / Liveness / Availability Probes**: Detect non-zero process exits, panics/segfaults, timeouts, stuck clients, and failure to recover after nemesis healing.

---

## 6. Master Reference Table of Official Jepsen Reports (Selected 2013–2026)

| System & Version | Year | System Type | Primary Bug Classes Found | Key Trigger(s) |
|---|---|---|---|---|
| **Kafka 0.8** | 2013 | Streaming log | Class 3 (Ack write loss), Class 7 (Defaults) | Partition, weak `acks` |
| **RabbitMQ** | 2014 | Message broker | Class 1 (Split-brain), Class 3 (Ack loss), Class 5 (Blocked queues) | Partition |
| **Elasticsearch** | 2014 | Search / Doc store | Class 1 (Split-brain), Class 3 (Silent data loss) | Partition, crash |
| **ZooKeeper** | 2014 | Coordination (Zab) | *Passed core linearizability* (given fsync) | Partition, crash |
| **etcd 0.4.1 / Consul** | 2014 | Coordination (Raft) | Class 1 (Stale / non-linearizable reads) | Partition |
| **Cassandra** | 2014 | Wide-column / LWT | Class 1 (LWT non-linearizability), Class 3 (LWW loss), Class 4 (Counter drift) | Partition, clock skew |
| **RethinkDB 2.1.5 / 2.2.3** | 2016 | Document DB | *Passed base*; reconfiguration edge cases in 2.2.3 | Membership reconfig |
| **VoltDB 6.3** | 2016 | In-memory SQL | Class 1 (Stale reads), Class 2 (Dirty reads), Class 3 (Lost updates) | Partition |
| **MongoDB 3.4 / 3.6 / 4.2.6** | 2017–20 | Document DB | Class 1 (Retrocausal, causal), Class 2 (G1c, SI failure), Class 3 (Rollback loss), Class 7 (Defaults) | Clean, partition, crash, balancer |
| **CockroachDB beta** | 2017 | Distributed SQL | Class 2 (Timestamp collision), Class 4 (Retry double-apply) | Clean concurrency, faults |
| **Tendermint 0.10.2** | 2017 | BFT consensus | *Upheld BFT safety ($< 1/3$)*; documented latency/fsync | Partition, skew, reconfig, Byzantine |
| **Hazelcast 3.8.3** | 2017 | Data grid | Class 1–4 (Stale/dirty reads, lost updates, non-exclusive locks, non-unique IDs) | Partition |
| **Aerospike 3.99.0.3** | 2018 | KV / Doc (SC mode) | Class 1 (Impossible values), Class 3 (Loss on $>k$ crash or $>27$s pause/skew) | Partition, pause, clock skew, crash |
| **Dgraph 1.0.2 / 1.1.1** | 2018–20 | Graph DB | Class 1 (Sequential), Class 2 (SI), Class 3 (Loss), Class 4 (Dup upserts), Class 5 (Deadlocks) | Crash, join, **tablet migration** |
| **FaunaDB 2.5.4** | 2019 | Document DB | *No safety violations found* | Partition, crash |
| **TiDB 2.1.7** | 2019 | Distributed SQL | Class 2 (Read skew, P4 lost updates via auto-retry), Class 6 (DDL race, crash), Class 7 | Clean concurrency, startup |
| **YugaByte DB 1.1.9 / 1.3.1** | 2019 | Distributed SQL | Class 2 (G2-item), Class 5 (Recovery), Class 6 (DDL `DEFAULT` → `NULL`) | Partition (tserver–master), DDL race |
| **etcd 3.4.3** | 2020 | Coordination (Raft) | *KV strict-serializable*; Class 4 (Unsafe locks / unvalidated expired lease), Class 7 | Process pause / lease expiry |
| **PostgreSQL 12.3** | 2020 | Relational DB | Class 2 (G2-item under `SERIALIZABLE`), Class 7 (`REPEATABLE READ` = SI) | Clean concurrency |
| **Redis-Raft 1b3fbf6** | 2020 | Consensus KV | 21 bugs: Class 1 (Split-brain), Class 2 (G1a), Class 3 (Total loss, corruption), Class 5 (Loops), Class 6 (Crashes) | Crash, failover, partition |
| **Scylla 4.2-rc3** | 2020 | Wide-column | *Behaved as documented* (inherent LWW lost-update tradeoffs) | Partition, crash |
| **Radix DLT 1.0-beta** | 2022 | BFT Ledger | 11 safety bugs: Class 1 (Stale/non-monotonic), Class 2 (G1a/G1b), Class 3 (Committed tx marked `FAILED`) | Gossip/network faults |
| **Redpanda 21.10.1** | 2022 | Streaming (Kafka) | 10 bugs (7 safety, 3 liveness): Class 2 (G1a, G1c), Class 3 (Lost/stale msgs, offsets), Class 5, Class 6 (Crashes) | Crash, partition |
| **MySQL 8.0.34** | 2023 | Relational DB | Class 2 (MAV violations, lost updates), Class 7 (`REPEATABLE READ` hybrid semantics) | Clean concurrency |
| **RavenDB 6.0.2** | 2024 | Document DB | Class 2 (P4 lost updates, fractured reads) | Clean single-node |
| **Datomic 1.0.7075** | 2024 | Temporal DB | *Inter-tx serializable*; Class 2 (Concurrent intra-tx semantics), Class 7 | Clean concurrency |
| **jetcd 0.8.2** | 2024 | Client library | Class 2 (G1a, G1c, P4 lost updates), Class 4 (Non-idempotent retry) | Faults causing ambiguous client errors |
| **Bufstream 0.1.0** | 2024 | Streaming (S3+etcd) | 5 bugs: Class 3 (Ack write loss even when healthy), Class 4 (Spurious zero offsets), Class 5 (Stuck clients) | Clean + faults |
| **Amazon RDS PostgreSQL 17.4** | 2025 | Managed SQL | Class 2 (Long Fork between primary & secondary) | Concurrent tx + replication |
| **TigerBeetle 0.16.11** | 2025 | Financial OLTP | *Passed strong serializability & bitflips*; Class 5 (Retry forever, latency), Class 6 (7 crashes, multi-predicate query bug) | Clean, upgrades, node failure, bitflips |
| **Capela dda5892** | 2025 | Dist. runtime | Class 3 (Ack loss, vanishing partitions), Class 5 (Perf cliff), Class 6 (4 lang bugs, 14 panics/mem corruption) | Clean + faults |
| **NATS 2.12.1** | 2025 | Streaming (JetStream) | Class 1 (Split-brain divergence), Class 3 (LazyFS power-loss amnesia, minority bitflip cascading loss), Class 7 | **LazyFS**, **bitflip**, pause, crash |
| **MariaDB Galera 12.1.2** | 2026 | Multi-master SQL | Class 1 (Stale reads), Class 2 (P4 lost update w/o faults), Class 3 (Default non-flushing loss + partition/crash loss), Class 7 | Clean, crash, partition |
| **Orkes Conductor 5.3.2** | 2026 | Workflow engine | Class 3 (Ack workflows abandoned/forgotten), Class 4 (Complete w/o executing), Class 5 (Delays) | Crash / concurrency |
| **ParticleDB 1.1.4** | 2026 | Multi-model AI DB | 96 bugs across Class 2 (Isolation), Class 3 (Loss), Class 4 (Resurrected tables), Class 6 (SQL/type/row bugs) | Clean single-node + faults |

---

## 7. Key Takeaways for Formal Verification Comparison

1. **Distributed bugs are not just consensus bugs.** While classic Jepsen reports exposed consensus/partition flaws (split-brain, stale reads), recent reports (2020–2026) show that a huge share of critical safety bugs live in **transactional isolation engines** (`Elle` cycles), **client/server retry layers** (`jetcd`, `TiDB`, `CockroachDB`), **storage/fsync/checksum boundaries** (`NATS`, `MariaDB Galera`), **reconfiguration/shard migration** (`Dgraph`, `RethinkDB`), and **query/type/crash layers** (`ParticleDB`, `TigerBeetle`, `Capela`).
2. **Many bugs require multi-object, multi-transaction, or real-time history reasoning.** A checker can evaluate linearizability or look for dependency anomalies within one concurrent history. Linearizability asks whether a legal sequential ordering respects real-time precedence. A bounded monitor can record the history needed for this check.
3. **Environment fidelity matters decisively.** `LazyFS` (un-fsynced crash amnesia), `bitflip` (silent minority corruption), `SIGSTOP` (long process pauses breaking leases), asymmetric partitions, and clock skew routinely break systems that pass clean crash/symmetric-partition tests.
4. **Defaults and glue code break formally sound cores.** Even when an underlying Raft or MVCC core is strong (as in etcd 3.4.3 or PostgreSQL 12.3), bugs appear at the lock/lease API layer, the client library (`jetcd`), the replication-to-read-replica bridge (`RDS`), or default durability flags (`NATS`, `Galera`).
