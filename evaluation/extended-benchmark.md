# Extended verification: comparative benchmark (issue #2)

## What was tested

This is a controlled finite-model evaluation of the proposed Property Scout
extension, not a replay of Jepsen's production-system workload. The earlier
Jepsen comparison was a taxonomy, not an executable benchmark. The original
16-case graph suite, which contains existing provided and seeded model
variants, is reused without executing or editing any changed external source.
The new mathematical examples exercise the missing verification contracts
identified in that taxonomy. The two additional driver comparisons run only
the unchanged pinned source modules. No new external-system defect is claimed.

The machine-readable measurements are in [extended-benchmark.json](extended-benchmark.json).
The [runner](extended_benchmark.py) uses the pinned frontend and its history
checker, the same Python client, frozen model graphs, and the old frozen LTL
ranking. Branching hypotheses are generated only from the clean graph, with
the default 30-candidate cap and lexical roles. A detection means a formerly
verified, exercised property becomes violated. The original LTL report's
fairness choices remain frozen; branching queries use no implicit fairness.
Neither set of inferred properties automatically establishes a requirement.

## 1. Existing suite — matched graphs

| Verification method | Cases distinguished / 16 |
|---|---:|
| Original LTL shortlist (top 10) | 8 |
| Original LTL, all ranked | 9 |
| Branching alone | 5 |
| Top 5 LTL + up to 5 passing/exercised branching hypotheses | 8 |
| Top 10 LTL + all passing/exercised branching hypotheses | 8 |
| All ranked LTL + branching | 9 |

The rerun exactly reproduced every historical first-hit rank. The extension
found no additional case on these fixtures, and none of the queries was
inconclusive. These fixtures test many safety and progress changes that LTL
already handles. In total, the 12 clean models generated 52 checked branching
hypotheses, of which 29 were verified and exercised. This panel measures
incremental discovery value, not a ceiling on what CTL* can express.

## 2. New contract-specific controlled examples

Two elementary graphs have the same visible infinite traces but different
branching possibilities. Unconditional and conditional recoverability were
both distinguished by the branching miner, but not by any ranked original LTL
property. An equivalent duplicated-state control in each case was accepted.
The graph labels and step observations remain identical in each pair, and
fairness is disabled. The toy cases illustrate an expressiveness boundary;
they are not an independent sample of real protocol defects.

Nine toy history pairs exercise register linearizability, read-your-writes,
monotonic reads, and six bounded known-version-order transaction anomaly
classes: G1a, G1c, G-single, P4, G2-item and Long Fork. The history checker
receives explicit reviewed action mappings; these are **not** automatically
inferred from source. The examples are adapted from the checker contract and
tests, so this is integration coverage rather than held-out accuracy.

| Method | Nonconforming cases flagged / 9 | Legal numeric renaming controls flagged / 9 |
|---|---:|---:|
| Original LTL, event-type observations only | 0 | 0 (same visible traces) |
| Original LTL, event values exposed as explicit step propositions | 8 | 9 |
| Bounded history oracle, declared contract | 9 | 0 |

With only the coarse observations the old miner cannot distinguish the
history pairs. Giving it a favorable full event-value vocabulary recovers 8/9,
but flags all legal renamings too. Those are real changes in value-specific
trace properties, not necessarily contract violations. This is why regression
flags require review. The history oracle checks the declared general
contract; it accepts the nine reference and nine legal-control histories,
and flags the nine nonconforming ones, with no path truncation or inconclusive
results. This is not proof that a manually written LTL or ghost-state
contract could not express the same bounded conditions.

## 3. Coverage of generated environments

The two versions of each driver execute different finite environments.
Their state counts therefore are **not** directly comparable as a speed or
defect-coverage metric. All exports were run twice per generation, and each
generation was repeated three times with the same graph hash.

| Driver | Original states / edges | Extended states / edges |
|---|---:|---:|
| Go RawNode (same Raft source) | 112 / 111 | 67 / 66 |
| Rust prepare/vote, reliable | 182 / 397 | 4,465 / 12,488 |
| Rust prepare/vote, legacy loss environment | 334 / 733 | 4,465 / 12,488 |

The richer Raft harness uses directed partitions, a competing election,
point-in-time reads and simulated storage durability; the Rust one adds
loss, duplicate delivery, crash/restart and timeout/retry. Raft's new graph
is smaller because it samples a different schedule family, not because of a
proven acceleration or containment of the original schedules. The Rust
graph has about 24.5 times the reliable model's states and 13.4 times the
old loss model's states. It remains below the 10,000-state cap.
The results cannot be extrapolated to runtime Jepsen nemeses, real network
or disk behavior, arbitrary APIs or multiple independent fault events.

## 4. Audited graph quotient

In a deliberately symmetric mathematical example consisting of disjoint
copies of a two-state model, the proposed partitions reduced 20, 200 and
2,000 states to two. Both LTL completion and branching recoverability
verdicts matched before and after reduction. This is a sanity check and
an intentionally favorable bound, not a representative protocol speedup.
The quotient still requires generating and auditing the original graph.
It does not yet raise the maximum exploration budget in Property Scout.

## 5. Timing

The old and new pinned release engines were timed on identical frozen LTL
rechecks across the 16 variants, with the same current Python client and
independent trace validation. Three alternating old/new trials produced:

| Engine | Wall-clock runs (s) | Median (s) |
|---|---|---:|
| Before the change | 9.89, 11.75, 13.63 | 11.75 |
| After the change | 10.08, 9.76, 9.39 | 9.76 |

All ranked verdicts matched. The new median is about 17% lower. With only
three repetitions on a shared execution environment, this shows no observed
slowdown on this specific workload, rather than demonstrating a statistically
robust speedup across models. This compares engine releases, not changes in
driver workloads.

In the separate matched-graph run, the 16 frozen LTL rechecks took 10.49 s;
the added branching rechecks took 0.60 s (about 5.8% extra), plus 0.17 s for
clean-graph branching discovery. This is opt-in, not a cost imposed on the
default LTL workflow. The median rich-driver generation times were 1.15 s
for Go and 1.42 s for Rust with warm dependency caches. Driver timings
include compilation and both repeatability runs, not just graph exploration.

On the 2,000-state deliberately symmetric toy example, median two-query
checking time fell from 0.175 s to 0.0073 s, with an additional 0.0069 s
for the partition audit. The original graph was already constructed
before the timer. This is not an estimate of realistic pre-exploration
symmetry savings.

## Reproduce

Use Python 3.12 and the release checker pinned in the root README. Run this
from the repository root with the appropriate environment variables set:

```sh
python -m evaluation.extended_benchmark -o /tmp/scout-extended.json
```

Optionally include the unchanged, pinned source checkouts
(Raft `f35a02212416d045c574e30aa59d4b07c4b8d732`, ESP-NOW
`f54dda2aa9d5f9e83ceffd600c61083a43621aaf`) and an old release checker built
from the previous frontend pin (`94417d7d7a6c2ba6d3488f12ac5584562983e4d9`):

```sh
python -m evaluation.extended_benchmark \
  --raft ../raft --prepare-vote ../espnow-protocols-rust/protocols/two-phase-commit \
  --old-engine ../stateright-frontends-old/engine/target/release/stateright-engine \
  -o /tmp/scout-extended-full.json
```

The timings depend on the machine, compiled build profile and warm caches.
The pinned observations, ranking checks and verdict comparisons are the
reproducible behavior checks. A broader independently curated, held-out set
of abstract requirements, environment choices, and hand-reviewed history
mappings is necessary before claiming general coverage improvements.
