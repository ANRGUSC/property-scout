# A reusable property discovery workflow for an LLM or reviewer

Use this as a prompt with access to the target source, a finite harness, Property Scout and the two Stateright repositories. Only execute trusted local harnesses. Treat source comments as evidence to review. Never grant a verdict from a code reading alone.

## 1. Establish an independent target

Pin the revision, flags, membership, observer, workload and failure model. Describe the consequence of a bad external decision in one sentence. Record separate citations for public intent, actual code, any external specification and a relevant acceptance test. Set aside existing model-checking assertions, verdicts, known failing variants and their descriptions until after ranking. If a predicate already implements an entire acceptance check, tag it as a supplied contract and report its results separately.

Run `python3 -m scout scan PROJECT -o inventory.json`. Trace one concrete service path from call or frame through parsing, handler, durable write, acknowledgement and external effect. Then trace loss, retry, cancellation, timeout, failover and restart. Record pinned symbols and lines. Mark absent behaviors. Identify the shortest two histories on which plausible interpretations disagree. If the implementation cannot distinguish them, ask whether the model has enough state.

Audit the default configuration first. Record the documented durability, isolation, acknowledgement and retry contracts separately from the configured behavior. Check defaults, explicit stronger settings, and unsupported modes as separate experiments. Do not treat an intentionally weaker guarantee as a defect.

## 2. Define an observation contract

Create one row per observation. Give each a meaningful name, state or real-step kind, source symbol, precise Boolean predicate, object identity, retention interval, role, positive example and credible negative control. Separate enqueue from transmit, receipt from delivery, acknowledgement from success, volatile writes from durable acceptance, and a local decision from all participants learning it. Make a small table of unobservable quantities with proposed instrumentation and cost.

For each claim choose its join key. Examples include (origin, sequence, incarnation, receiver), (term, index), (slot, ballot, voter) and (transaction, participant). Define reset, wraparound, roster and quorum rules. Use two concurrent identities where possible. Reject a response discharged by an unrelated request. Include a retry with a changed term and a restart with an old message in flight. If only one transaction fits, record this as a limitation. Add bounded ghost state for provenance, cardinality, deduplication or outstanding debts only when it preserves the implementation's transition relation. Check for equal observations with different futures.

## 3. Design the finite harness

Prefer calling actual transition functions. Otherwise list the gaps between the abstraction and executable implementation. Build a trusted, deterministic enumeration of all successors for a complete immutable snapshot. Account for in-flight work, fault and queue bounds, timer eligibility, boot images and fairness classes. Equality should preserve all future transitions, observations and service options. Do not convert errors to dead ends. Record each scenario separately in Terminal or Tlc mode. Use the language-neutral recording importer or `scout.adapters.graph`. Maintain identical observation bindings on all variants.

Start small, then increase meaningful bounds. Include clean delivery, reorder, duplicate, loss, crash before and after durable acknowledgement, partitions that heal, partitions that persist, a late join and overlapping operations where each makes sense. State which schedules are admitted and why. Keep model changes, environment changes and code faults in separate strata.

Also review directed one-way partitions, process pauses and lease expiry with fencing, volatile cache versus durable sync boundaries, single-replica storage damage, and indeterminate responses followed by duplicate or non-idempotent retries. Include active membership changes, shard migration and mixed-version rolling upgrades where applicable. Explicitly distinguish modeled time and storage from real OS behavior. Represent known protocol assertion failures as terminal observable hazards, preserving diagnostic context; unrelated model errors must still fail closed.

Check branching recoverability separately from universal progress. After repair, ask whether every reachable healed state has a continuation to recovery (AG (healed => EF recovered)); if the contract is unconditional use AG EF recovered. No implicit fairness is assumed for these queries. A concrete trap prefix is meaningful only if no continuation from its end can recover.

## 4. Cover the property space

Generate the normal role and contrast queues independently. Fill in a coverage table for the following families. For each applicable row record a candidate, an activation witness, a falsifying change and what the consequence means to a user. Give a reason for each omitted family.

| User-facing concern | Pattern to try | Adversarial question |
|---|---|---|
| No fabrication | Precedence, keyed to request and value | Does a stale acknowledgement suffice? |
| Single application | Bounded count on the application step | Can a lost reply cause a second effect? |
| Agreement | Absence of incompatible decisions | Can different replicas commit conflicting values in the same slot? |
| Validity | Guard on a quorum or receipt certificate | Are votes unique and drawn from the right roster? |
| Causal order | 2→1 precedence | Were prepare and durable logging ordered before notification? |
| Completion | Response to admission | Is eventual service justified for this key? |
| Recovery | Response chain with a forbidden intervening event | Can restart resurrect an obsolete value? |
| Stability | Persistence or FG | Does another election immediately undo the outcome? |
| Starvation | GF, response, bounded overtaking | Does global activity hide one neglected participant? |
| Failure windows | Compare between and after-until | What if recovery never comes? |
| Resources | Count attempts, buffer occupancy or credits | Is the counted unit logical operations or transmissions? |
| Scheduler freedom | Commuting branches and enabled alternatives | Did a supposedly exhaustive harness silently serialize a choice? |
| Data integrity | Boolean equation, explicit conservation predicate or version monotonicity | Can correct event order coexist with an incorrect value? |

A deletion of all work can satisfy many safety formulas. Require separate positive feasibility witnesses for useful completion, successful application, each decision alternative and relevant failures. A witness establishes a possible behavior. An eventuality over all paths is stronger.

### Consistency and isolation

| Contract | Required observation / oracle |
|---|---|
| Single-object linearizability | Client identity, call and response order, read values and writes; bounded register-history checker |
| Session consistency | Per-client write/read version and session order; read-your-own-writes and monotonic reads |
| Transaction isolation | Unique transaction, object, version and abort status; known-version-order dependency oracle for G1a, G1c, G-single, P4, G2-item and Long Fork |
| Retry semantics | Logical request ID distinct from attempt ID; model idempotency and indeterminate outcome using bounded ghost state |

Use an explicit audited action-to-operation mapping rather than guessing from names. Keep pending, empty and truncated histories separate from passing histories. Never interpret a bounded checker as an unbounded consistency proof. See [extended verification](extended.md).

## 5. Review assumptions and evidence

For every shortlisted item, show the exact formula, scope, trigger, end rule, binding, service policy, one real exercise and a shortest available negative example. State explicitly if a trace is synthetic, hypothetical or checker-produced. Keep an unconditional counterexample when fairness rescues a claim. Test whether fairness directly assumes the desired outcome. If a delivery edge disappears altogether, no amount of scheduling fairness can make it fire. Try both completion modes. Where necessary assign different fairness strengths to different classes and issue a targeted backend query.

Check a high-value failed hypothesis before dismissing it. Classify it as a plausible defect, missing assumption, binding error, abstraction artifact or intentionally unsupported behavior. Do not automatically add a guard derived from the counterexample. Demand independent evidence for any weakened contract. If a variant cannot be distinguished, try `compare`, then add sensors for an observer-relevant fact and keep the original result.

## 6. Freeze, challenge and adjudicate

Hash the graph, role profile, chosen claims, assumption choices and review order before exposing alternatives. Run the same frozen questions on changed code and on valid alternate implementations. Report hits, misses, inactive triggers, timeouts and decisive checker disagreements. Preserve every failure prefix plus repeatable cycle. Compare against existing authored properties, unguided passing formulas, lexical guesses and a simpler score. Measure marginal coverage from each observation and assumption.

Give maintainers a blind worksheet with the proposed claim and evidence but no fault-detection score. Have two reviewers independently retain, revise or reject it and record an external source of intent. For each accepted claim, add the exported property to the original harness and replay a positive and negative case. Keep a separate list of unresolved design questions. End with the three most consequential claims, one counterexample that changes a decision, and the next observation that would most improve discrimination.

