# Semantics, evidence and limitations

## A specification has two independent parts

The observation is the meaning of a fact in a source snapshot or on a transition. The temporal pattern is the obligation imposed on a sequence of those facts. A third choice, the execution model, determines which sequences are admitted. A pass establishes the obligation for this model only. Discovery starts with a finite, deterministic successor enumerator or a complete recording. The optional LLM maps intent to observations, reviews overclaims and proposes additional tests. It does not supply model-checking verdicts.

### What came from the catalog

[Dwyer, Avrunin and Corbett](https://doi.org/10.1145/302405.302672) organize property requirements by behavioral family and scope. Their [survey](https://matthewbdwyer.github.io/psp/specifications/index.html) preserves context and source as well as formulas. Its [raw records](https://matthewbdwyer.github.io/psp/specifications/ALL.txt) even include an SC1 example whose text asks for a difference of two while the LTL says one. Require a distinguishing example when binding natural language to an observation. The catalog is a source of candidate structure, not executable ground truth.

[Scopes](https://matthewbdwyer.github.io/psp/patterns/scopes.html), [notes](https://matthewbdwyer.github.io/psp/patterns/notes.html) and the [FAQ](https://matthewbdwyer.github.io/psp/FAQ.html) motivate the boundary rules below. The compiler derives interval-sensitive operators rather than mechanically copying the [LTL page](https://matthewbdwyer.github.io/psp/patterns/ltl.html). Some displayed mappings have unbalanced parentheses, and expressions for the same family can differ in urgency at different scopes. The implementation consistently follows the stated intent and records its interpretation here. The catalog also provides [CTL](https://matthewbdwyer.github.io/psp/patterns/ctl.html), [QRE](https://matthewbdwyer.github.io/psp/patterns/qre.html), [GIL](https://matthewbdwyer.github.io/psp/patterns/gil.html) and [INCA](https://matthewbdwyer.github.io/psp/patterns/inca.html) views. The executable backend uses universal LTL. A branching question such as whether recovery remains possible from every state needs a separate reachability analysis.

### Observation and interval conventions

At i, state atoms read sᵢ and step atoms read the outgoing edge. A synthetic loop carries no step atom. A persistent state predicate counts as one run for bounded existence. Each matching step counts separately, even on adjacent edges. A state opening includes its position. A step opening starts at the next position. All closers are excluded. For a step closer this convention also excludes the source state at the closing position. Introduce a state boundary in the successor if the application needs a different convention.

| Scope | Intervals |
|---|---|
| Global | Whole infinite path |
| Before R | Prefix before first R, only on paths with an R |
| After Q | Suffix from the first Q with the opener convention above |
| Between Q and R | For every Q without simultaneous R, end at the first subsequent R. Ignore an unclosed interval. |
| After Q until R | Same start rule, but continue forever when R never comes |

Overlapping Q occurrences can create overlapping obligations. For one window per phase, bind a rising edge or a single entry marker. A first-position R makes the before interval empty. Simultaneous Q and R open no between or after-until interval. Existence fails on an actual empty interval. A response due at R is too late. In a scope with closer R, eventually b becomes `¬R U (b ∧ ¬R)`. Throughout b becomes `b W R`. Nested eventualities get their own boundary guards. Here U is strong until and W permits its left operand to persist forever. Global response permits a simultaneous goal. If strict progress is intended, measure separate transition events or use the next state.

### Compiled families

| Family and argument order | Meaning |
|---|---|
| absence(p), universality(p), existence(p) | No p, always p, at least one p on every applicable path |
| bounded(p,n) | At most n state runs or matching actions. Default one, compiler supports one through eight. |
| precedence(a,b) | If b occurs, an a has occurred at or before its first occurrence |
| response(a,b) | Every a is eventually answered by b, possibly now |
| precedence21(a,b,c) | Every c has an a strictly before a b at or before c |
| precedence12(a,b,c) | Any b with a later c has an a by that b |
| response12(a,b,c) | Every a has a b now or later, then c strictly later |
| response21(a,b,c) | Each a followed later by b requires c at or after that first subsequent b |
| constrained(a,b,z) | Respond with b and exclude z from the trigger through the position preceding the answer |
| constrained12(a,b,c,z) | Respond with a b then c, excluding z from b up to c |
| guard(effect,evidence), exclusion(a,b) | Same-position implication or mutual exclusion |
| stability(p), recurrence(p), stabilization(p) | Persistence after first truth, GF p, FG p. These three are global. |

The two chain directions have deliberately different trigger semantics. One response may satisfy multiple outstanding stimuli. For a per-operation guarantee use keyed observations, bounded instrumentation of pending operations, or counters. Event identity belongs in state when it affects future obligations. No probability, real-time deadline or unbounded quantifier is inferred.

## How the filter works

1. Enumerate all unary and pair templates over active names. Exclude role-only service and idle probes. Generate higher-arity candidates by joining typed starts, evidence, outcomes and faults. Limit paths and constrained triples to 24 each, two blockers per response chain and three guessed windows. Explicit windows replace guesses. The compiler covers 73 family/scope cells. Default discovery samples cells rather than applying all 73 to every tuple. Supply `extra` entries for uncovered high-value hypotheses.
2. Reject self-reference, boundary reuse, incompatible object keys, invalid guard kinds and symmetric duplicates. These are conservative heuristics. A repeated-symbol chain can be meaningful, so a specialist can invoke the compiler directly. Each candidate has a stable within-model ID. The audit distinguishes deferred work from semantic rejection.
3. Check each property separately, reusing the graph and interning common formula nodes inside a batch. A negative result includes a repeatable infinite execution. The engine replays it, tests fairness and evaluates the formula. The Python client also uses the frontends' independent fixed-point interpreter. A graph error aborts a batch. A product limit cannot count as a pass.
4. Check the universal statement that no trigger can occur in an applicable interval. A violation of this probe is a positive exercise witness. In JSON the value `activation = Violated` therefore means exercised. The same path must reach both the trigger and any required closer. For response and constrained response also look for a trigger while the goal is still false. Screen missing exclusion alternatives and constant guard predicates. Preserve high-priority counterexamples as challenges, including the lasso under a weaker assumption when fairness rescues a claim. These checks cover selected forms of vacuity. They do not constitute general subformula vacuity detection.
5. Progress candidates are evaluated without fairness, then under all named classes weakly and strongly when supplied. Weak service excludes ignoring a continuously enabled class forever. Strong service applies when opportunities recur infinitely often. The least sufficient tested setting is recorded. This is a diagnostic ordering, not minimization over all subsets or mixed class strengths. A class naming the only action that achieves a goal can simply assume the service at issue. Audit it independently. Safety receives no fairness restriction.
6. The role-guided policy uses declared consequences and deterministic weights in `scout/miner.py`. It rewards delayed exercise, downweights conditional and scoped answers, and greedily rewards coverage of additional families, observations and intervals. The lexical policy uses the same algorithm with inferred roles. The contrast policy can reconsider lower-priority passing candidates with exercise. It uses up to 80 shortest stems, bounded extensions to length 20, and at most 4,000 synthetic edits distributed across halting, repeating, hiding, skipping and toggling observations. A bit-parallel interpreter compares the original and edited words, padding the final state forever. Greedy selection rewards new contrasts per edit class with smaller rewards for repeat coverage, new variables and families. A final observation on a truncated path is artificial. Contrasts never establish a verdict or imply the synthetic behavior is executable.
7. The relational pass infers exact two-input conjunctions across different field stems only when all four input combinations occur. It also finds commuting diamonds with a common successor and synthesizes a conjunction of up to three literals describing the source states. It checks the continuing availability of both alternatives through independently derived enabled predicates. This asks for scheduler freedom. Removing a legal schedule may be an intentional refinement. It need not violate protocol safety. The exported Python shortlist covers PSP cards. Supplemental relations remain separate in JSON.

## What the study can and cannot tell us

The 12-case pilot includes eight teaching models, one Go mixed-version Raft harness, two variations of one Rust escrow model and one Rust four-node transaction harness. Held-out outcomes do not enter ranking code. The developers knew the case studies and their fault mechanisms, and some observation choices encode substantial domain knowledge. The synthetic edit method was developed after seeing pilot performance. Results are a development study. The four additional Rust control and commit models used the contrast method without manually assigned roles. Their source was inspected during adapter development. Subsequent relational additions followed review of their failure modes.

For each variant first freeze the baseline schema, formulas, ranking and fairness choice. A detection means Verified becomes Violated under that same choice. For N passing candidates and d that distinguish a fault, the chance that k uniformly sampled without replacement detect it is one minus C(N−d,k)/C(N,k), with k capped at N. Sum per-fault probabilities for expected detections. This needs no independence assumption and gives no population confidence interval. Eligibility and rankings are separate. A pilot fault caught by a brittle incidental assertion still counts. Read the actual claim and trace before accepting it.

Reordering, relabeling and duplicating equivalent edges preserved 707 exercised passes. These checks test implementation consistency only. Use a second, semantically different correct release to estimate accidental restrictions. Have two reviewers independently label anonymized cards useful, revise, reject or unknown, then report precision at k, pairwise agreement, time to an accepted claim, benchmark recall, additional distinctions over existing tests and false alarms per accepted release. Keep unseen repositories and fault families outside development. Store blind annotations before revealing mutations. If estimating uncertainty, sample whole repositories or scenario groups instead of treating neighboring mutants as independent.

### Related work

- [Dwyer, Avrunin and Corbett, ICSE 1999](https://doi.org/10.1145/302405.302672) provide the pattern language and survey.
- [Beer, Ben-David, Eisner and Rodeh, 2001](https://research.ibm.com/publications/efficient-detection-of-vacuity-in-temporal-model-checking) motivate exercise witnesses and checking trivial validity.
- [Perracotta, ICSE 2006](https://www.cs.virginia.edu/~evans/pubs/perracotta.html) motivates inference under imperfect evidence and filtering rules.
- [Lemieux, Park and Beschastnikh, Texada, ASE 2015](https://www.cs.ubc.ca/~bestchai/papers/texada-ase15_final.pdf) motivates parameterized LTL mining and shared subexpressions. Here exhaustive finite-model checking and contrasting interventions complement trace-based inference.

