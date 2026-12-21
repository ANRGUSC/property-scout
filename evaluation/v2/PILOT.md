# Paired pilot protocol

Freeze the predictions separately before running the comparison. Supply the same
four held-out finite machine directories (20 configurations × 3 requirements)
to four fresh solvers. Only the campaign exports, contract, selected tool and
Frontends dependencies are in scope. No access to role assignments, other
solutions or results while solving. This is procedural separation in a shared
workspace. The authors know the labels and this is not a secret test set.

| Arm | Available starting point |
| --- | --- |
| A | Direct Stateright Frontends |
| B | Property Scout at 65786c2, before project support |
| C | Property Scout 2.0 RC with a single operator |
| D | Same RC with a persisted handoff and a separate reviewer |

Allow one solver per arm, up to 10 minutes elapsed per arm including review,
20 distinct scheduled configurations, one deliberate pause after the first
two configurations, and up to two complete primary passes per configuration.
Record resubmissions of completed configurations separately from required
audit repeats and sensitivity probes. Count every requested decision, including
unsupported and unfinished work. Use the same native toolchain where needed.
Keep a runnable solver and evidence of its decisions. No hand-edited verdicts.

Score by matching (machine, configuration, requirement) and raw verdict
against frozen predictions. Report correct, incorrect, absent/inconclusive,
unnecessary repeated configurations and any disagreement. A correct raw
decision does not constitute implementation validation or human signoff.
Report separately whether runs resumed and whether reviewer findings
changed a decision. Do not extrapolate workflow speedups from checker throughput.

Release targets require zero unexplained disagreements, replay of every
counterexample, no incorrect promotions, recovery at every tested interruption,
three independent clean installs, and independent evidence of at least 30%
more validated coverage and 50% less duplicated work at matched cost.
This small pilot cannot establish the last two targets if a baseline saturates,
has zero duplication, or usage and independent validation are unavailable.
