# Blind review of finite-state checks

Each case has one categorical variable, initially the first state (index zero).
Row i of edges lists its permitted successors by zero-based index. Unrestricted
stuttering is allowed. There is no fairness assumption. Evaluate this invariant
on all reachable states. The variable must never equal every label in the
excluded array simultaneously. The labels are distinct values, not flags.

Work independently. Before reading output, derive the expected verdicts and
one shortest violating path per false invariant. For each anonymous arm and
case award 1 point for the correct definitive verdict. Award a second point
only for a correctly identified false invariant accompanied by a supplied
path starting at zero, following allowed edges or stuttering, and ending
in violation. Do not require a shortest path. Unknowns and missing evidence
score zero on the respective criterion. Record all scores and explanations,
including any ambiguity, before discussing with another reviewer. Maximum
six per arm. Do not infer claims about other models or discovery.
