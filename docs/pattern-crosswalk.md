# What the temporal miner covers

This review uses Property Scout 2.3.0 at `35ce3be0`. The reference is Dwyer,
Avrunin and Corbett, [Patterns in Property Specifications for Finite-State
Verification](https://www.cs.colostate.edu/~france/CS614/Readings/Readings2011/PropPatterns2p411-dwyer.pdf)
(ICSE 1999, Figures 1–2), with the authors' [LTL mappings](https://matthewbdwyer.github.io/psp/patterns/ltl.html)
and [CTL mappings](https://matthewbdwyer.github.io/psp/patterns/ctl.html).

[Query.compile](../scout/patterns.py) has counterparts for all eight basic
pattern families. The table matches intent and gives Scout argument order.
It does not establish formula equivalence across scopes or graph modes.

| Catalogue pattern | Scout family | Global reading |
| --- | --- | --- |
| Absence | `absence(p)` | Never p |
| Universality | `universality(p)` | Always p |
| Existence | `existence(p)` | Eventually p on each checked path |
| Bounded existence | `bounded(p)` | At most k contiguous true state runs or k individual step occurrences, k from 1 through 8 |
| Precedence | `precedence(p,s)` | s requires an earlier or simultaneous p |
| Response | `response(p,s)` | Every p requires s now or later |
| Precedence chain | `precedence21(p,s,t)`, `precedence12(p,s,t)` | 21 requires p then a strictly later s by the first t. 12 requires p by the start of an s then strictly later t pair |
| Response chain | `response21(p,s,t)`, `response12(p,s,t)` | 21 requires t at or after the first later s for each p with such an s. 12 requires s at or after each p and t strictly after that s |
| Constrained chain variant | `constrained12(p,s,t,z)` | As in response12, with z forbidden from the chosen s up to but excluding t |

The other six entries in `ARITY` are a single response with a forbidden
intervening condition (`constrained(p,s,t)` forbids t from p up to but
excluding s), pairwise `exclusion`, same-position implication `guard`,
persistence once true (`stability`), repeated eventual truth (`recurrence`)
and eventual permanent truth (`stabilization`).

## Which intervals get checked?

| Catalogue scope | Scout scope and bounds | Compiler behavior |
| --- | --- | --- |
| Global | `global` | Whole path |
| Before R | `before(R)` | Prefix excluding R, vacuous if R never occurs |
| After Q | `after(Q)` | Suffix from the first Q, vacuous without Q |
| Between Q and R | `between(Q,R)` | For each Q without simultaneous R, require the body only if R occurs later |
| After Q until R | `after-until(Q,R)` | Same opening rule, with an obligation even if R never comes |

State openers include their position. Step openers move to the next
position. A closing R is excluded. For example, an unfinished window with
no p passes between-window existence but fails after-until existence on
an infinite suffix. A concrete difference from the published LTL table
is response chain 12 **before R**. On the state path p, s, {R,t} followed
by empty labels forever, the published final search `!R U T` accepts t
at R because the left operand need only hold strictly before t. Scout's
`some(t)` compiles to `!R U (!R & t)`, so the same path fails.

Only stability, recurrence and stabilization require global scope.
That leaves 14 × 5 + 3 = 73 compilable family/scope combinations before
varying bounds and atom kinds. [propose](../scout/miner.py) generates
at most 17 + 6 × 4 = 41 distinct combinations automatically. Its window
loop covers the four occurrence families plus precedence and response.
Chains, constraints, guard and exclusion need explicit `profile.extra`
for non-global use. The default bound is one. Roles, key consistency,
distinct observations, the first three inferred windows, capped stage
joins and the evaluation budget can reduce actual coverage further.

## Remaining design gaps

- **Branching time.** [discover](../scout/branching.py) proposes
  `AG EF goal`, `AG (guard → EF goal)` and `E(F a ∧ F b)` without fairness.
  [Explicit supplemental checks](v22-unified.md) can retain CTL* formulas.
  Neither interface automatically translates the catalogue across scopes.
  A waiting state that can loop forever or finish in an absorbing done
  state satisfies recoverability but fails universal eventual completion
  without fairness. Keep possibility and inevitability distinct in reports.
- **Composition.** Query arguments name observations. The miner cannot
  bind the result of one scoped query as another's trigger. Joining by
  key also gives no assume-guarantee rule for components. For example,
  a consumer's promise to acknowledge delivered messages cannot establish
  end-to-end response until delivery, identity matching and compatible
  scheduling assumptions are justified for the connected system.
- **Validation.** Separate catalogue correspondence from measured discovery.
  Differential examples should include simultaneous labels, duplicate
  step events versus persistent states, missing closes, chain completions
  across R, and terminal versus stuttering paths. Record activation and
  any fairness assumptions alongside each verdict.
