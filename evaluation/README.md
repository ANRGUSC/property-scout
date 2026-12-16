# Does Property Scout help a coding agent?

[Open the offline scorecard](Agent-Study.html) in a local browser. The strongest result is a tie. For these bounded scenarios an agent working directly with Stateright Frontends was a strong baseline. We measured no improvement in aggregate detection from access to Scout. Curated human or agent checks can be markedly more discriminating than the automatically ranked ten.

## Experiment

Six separate agents started without the parent conversation, one agent per arm per repository. They were given the protocol code, a common workload specification, the frontend libraries and a target of ten ranked checks with the same approximate time allowance. Arm A implemented a new driver using the frontends. Arm B could see the clean automatic report, reuse or adapt the driver, and add its own observations and properties. All agents could reason about protocol semantics. Tests used Stateright-TL. The automatic comparison uses the frozen CLI shortlist, with no agent edits.

Agents were instructed to stay in their allotted directories and to test only the unmodified source. The files lived on a shared filesystem. The researcher knew the systems and constructed the changes while agents were working, before scoring. This was a development comparison with the changes withheld by instruction. Materials were recorded in [cases.py](cases.py) and the ten harness files in [arms](arms) were hashed before variant execution. The study had no independent preregistration, process isolation or measured token and time budgets. The ranking code and driver templates had already been developed on these systems. The comparator is a capable agent given a workload, not an unattended repository-only prompt.

A detection requires a Verified → Violated transition at the same rank. Each arm verified all 30 baseline checks. Scores count distinct source edits with at least one failing claim, allowing k checks per system. Checks vary in logical strength, and some combine several predicates. No arm triggered on the three equivalent rewrites. That is a limited sanity check on false alarms.

| Method | Top 1 | Top 3 | Top 5 | Top 10 |
|---|---:|---:|---:|---:|
| A · Frontends agent | 6 | 15 | 17 | 18 |
| B · Scout-assisted agent | 6 | 15 | 17 | 18 |
| Automatic shortlist | 3 | 5 | 8 | 8 |

| Target and changed behavior | A top 3 | B top 3 | Automatic top 10 |
|---|---:|---:|---:|
| ESP-NOW 2PC · lost vote, skipped voter, inverted vote, silent report, reversed participant decision, forced no vote | 6 | 5 | 4 |
| SDDE · early refund, underfunding, skipped tick, wrong refund, late approval, blocked deposit | 4 | 4 | 0 |
| etcd Raft · rewritten data, absent retry, strict or weak quorum, ignored peer, skipped proposal | 5 | 6 | 4 |

The automatic driver stopped when a participant reported a value inconsistent with its own recorded decision. This is a driver-level assertion on the reversed-decision case. It counts as a missed temporal check. Using the broader pool of exercised passing formulas and supplemental relations distinguishes 12 of 18. Four additional detections come from escrow. [Detailed outputs](scores/scores.json) and the individual raw score files include all first-failing positions. The earlier 16-fault pilot in the repository used different target systems, observables, rankings and metrics.

The Raft quorum changes illustrate what to improve. Eventual convergence after healing can hold with both overly permissive and overly restrictive commit rules. The agents checked whether commit was allowed **at that moment**, while a minority was isolated. Similarly, a policy can reject legitimate operations without ever producing a bad payout. The agents asked which actions must remain available. Those are good targets for richer generation and Lean proofs.

The next useful experiment would hold out entire protocols, use independent designers for fault sets, separate driver-generation benefit from property-ranking benefit, and measure reviewer acceptance, time to first useful check and cost. A three-system tie cannot establish equivalence. No upstream defect or productivity gain follows from this study.

## Lean proof experiment

The `lean` command checks hashes of the [Rust source](https://github.com/ANRGUSC/sdde/blob/a209f15ee157b230966ea9afb201d1064857aca8/model-check/src/kernel.rs), its existing Aeneas extraction and standalone runtime. It applies the same import and syntax adaptations as that repository's script. It consumes the support and verification results for observed dependencies, changes due to actions, and availability of alternative actions. It emits a Lean predicate per mined relation, a candidate inductive region from the Rust snapshots, a proof of initial membership and closure under **every** action of the extracted transition, and induction for an arbitrary time index of an arbitrary valid execution. Dropping a successor from the finite region cannot discharge its closure obligation. The existing Properties.lean file is never imported.

Lean 4.36.0 checked 14 base and 19 deadline instances. Several describe the same concept in two modes. One example is the equivalence between a seller receiving five units and a refund to a participating seller. Another is that buyer approval leads to a seven-unit seller payout. Replacing seven with six in that obligation makes both closure certificates fail. See [theorem map](lean/theorems.json), [generated proof source](lean/Scout.lean), and [axiom audit](lean/check.log). The only recorded axioms are propext and Quot.sound.

The result applies to arbitrary run lengths in the fixed model. The trusted boundary includes correspondence to the original Rust, the adapted Aeneas runtime, the fixed initial state and the generated translation of observations. The bridge covers this pinned SDDE extraction and local state/step formulas. It does not prove general temporal liveness, the deployed contract or a whole implementation. Some mined claims are redundant or stronger versions of facts already documented in the target. A human should assess which claims matter before investing in more general proofs.

## Reproduce

Use the toolchain in the root README. Clone the following sources into siblings of property-scout or set `SCOUT_REPOS` to their absolute parent.

```bash
git clone https://github.com/etcd-io/raft ../raft
git -C ../raft checkout f35a02212416d045c574e30aa59d4b07c4b8d732
git clone https://github.com/ANRGUSC/espnow-protocols-rust ../espnow-protocols-rust
git -C ../espnow-protocols-rust checkout f54dda2aa9d5f9e83ceffd600c61083a43621aaf
git clone https://github.com/ANRGUSC/sdde ../sdde
git -C ../sdde checkout a209f15ee157b230966ea9afb201d1064857aca8
python3 -m unittest discover -s tests
bash evaluation/replay.sh "$PWD/rerun-study"
```

The script uses new output directories, pinned clean checkouts and temporary source copies. It runs the integration experiments, all frozen agent programs, automatic checks, score comparisons, and optionally Lean with a negative control. Install Lean 4.36.0 on PATH for the proof tests. The recorded [integration summary](evidence.json) covers a separate test of three targeted edits plus unchanged copies, storage corruption and final-message loss. Replaying the frozen programs reproduces the measurements. Recruiting new agents constitutes another trial.
