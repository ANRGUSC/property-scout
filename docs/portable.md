# Portable finite graph checker

The Python checker accepts a complete `scout/1` finite graph. It uses only the
standard library. For the manifest and the scope of a result, see
[verification campaigns](campaign.md).

## Semantics

A temporal claim must hold on **every** execution from every declared initial
state. Each position observes the current state's facts and the outgoing
action's events. `next` moves one position. `eventually` includes the current
position. A dead end repeats its final state forever without any events.
`Tlc` also permits this synthetic stutter wherever real actions exist.

The checker accepts Boolean `not`, `and`, `or`, `implies` and arbitrary nesting
of `next`, `always`, `eventually`, `until` and `weak_until`. In `p until q`,
q must eventually occur and p must hold strictly before the first q.
`weak_until` also accepts an execution where p holds forever.

### Fairness

A step predicate is enabled at a state if some real outgoing action has
that predicate. Taking a synthetic stutter never counts as taking the step.
For every selected fairness assumption the checker adds a premise to the
claim, evaluated on the same execution.

| Assumption | Premise required of a fair path |
|---|---|
| Weak | If the step is eventually continuously enabled, it occurs infinitely often. |
| Strong | If the step is enabled infinitely often, it occurs infinitely often. |

For example, if the scheduler repeatedly leaves and re-enters states where
a task is enabled, only strong fairness forces it to run. The checker encodes
these premises as `FG enabled → GF taken` and `GF enabled → GF taken`,
respectively. Enabledness is an internal state observation derived from
the actual outgoing steps. Ordinary trigger counts still measure graph
exposure, which can differ from exposure on fair executions.

### Recovery

For `kind: recover`, the formula is a single state atom. The question is
**AG EF goal**, whether each reachable state admits some path to the goal,
including a zero-step path. A state with a self-loop and an exit to the
goal can satisfy this claim even though always taking the loop violates
eventual delivery.

## Decision procedure and evidence

Without fairness assumptions the checker can prove `always P` directly when
P combines current state and step facts and `next` of individual state facts
with Boolean operators. It evaluates P on every reachable edge, including
synthetic stutters, reading each next fact from the destination. Every
execution consists of these edges, so a complete passing scan proves the
invariant. A failed predicate sends the original query to the tableau for
a counterexample. Nested next, next of a step fact and all other temporal
operators inside P also use the tableau. No results persist across queries.

The general decision procedure follows these steps.

1. The temporal checker searches for an execution satisfying the **negation**
   of the claim. It numbers subformulas bottom up. An obligation stores a
   subformula ID with a sign indicating its desired truth value.
2. For each possible action, the tableau expands obligations into alternative
   branches. Each branch requires a conjunction at the current position
   and passes another conjunction to the next position. For example,
   `p until q` can finish with q now or require p now and postpone itself.
3. A least fixed point cannot be postponed forever. These are positive
   eventualities and until formulas, negated always and negated weak until.
   For each, the branch must infinitely often leave it absent or discharge
   it. A cursor visits these conditions in order, advancing over all
   satisfied conditions on each transition. Completing a round marks a
   Büchi accepting edge.
4. Breadth-first search builds the reachable product of graph states,
   obligations and cursor positions. An infinite accepting path exists
   exactly when an accepting edge lies within a strongly connected
   component. The checker returns the path to that edge and a closed walk
   through it, or verifies the claim when there is no such component.
5. Recovery instead marks the reverse closure of the goal. A shortest
   path to an unmarked state witnesses failure.

A violated result contains the Frontends trace fields `start`, `prefix`
and `cycle`. Every hop records its action slot, label and destination.
Slot −1 denotes a synthetic stutter. The cycle repeats forever for LTL
and is empty for recovery. Selection follows initial-state and action
order. The temporal counterexample need not have minimum length.

## Limits

The configured node limit N applies separately to each query. The temporal
checker allows N product nodes, 5N product edges and 64N tableau expansion
steps. Recovery allows N rows and 5N real actions. The cooperative timeout
covers the batch for one model and query kind. Exceeding a budget yields
`Inconclusive` with a reason. No partial search gives a passing verdict.

Before a direct proof, the checker bounds what the tableau would spend on
a passing invariant. Let V count rows, E count edges including stutters,
D be the maximum outdegree, L count distinct formula nodes, K count distinct
next nodes and B be two raised to the number of distinct binary operators.
Expanding in descending node order visits each operator at most once on a
branch, so at most B branches test the body. Each row has at most two
product nodes waiting to falsify the invariant (initial and postponed).
Besides postponement, a branch can only pass a conjunction of next literals
to the destination. On a passing invariant each such conjunction fails at
that destination and creates no further successors.

With H equal to 2EB if K is positive and zero otherwise, conservative
bounds are 2V + H nodes, 2E + H edges and 2E(2 + LB) + HD(1 + K)
expansions. The last bound counts the root and postponed branch, each
body branch, then at most K literals and one completion per destination
action. If any bound exceeds its budget the checker runs the tableau
with the original limits. The same deadline applies throughout.

The tableau can grow exponentially in the formula size. A verdict concerns
only the supplied graph and its observables. An omitted transition, an
incorrect observation or an under-specified environment can change it.
The tests include all 192 three-position lassos with one state and one
step bit, multiple initial states, parallel actions and both stutter modes.
