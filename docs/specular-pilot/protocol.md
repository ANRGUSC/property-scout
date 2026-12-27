# Functional validation pilot

Freeze before running. Compare the existing-model verification stage only.
The inputs and scoring rules in blind/ apply to both tools. Translate the
same JSON directly to explicit state labels and transitions in Scout Tlc
mode and to one TLA+ variable with the same initial value and next relation
including stuttering. The invariant is G not (conjunction of excluded
labels). No source authoring, discovery, native cross-check, tuning or human
editing. The two genuinely different checkers receive one CPU core, one
worker, 60 wall seconds per case including startup after translation, no
retries on verdicts, no simulation and no early stopping across cases.
Shared host memory, no matched memory limit. Do not compare speed or memory.
Record timeout or infrastructure failure as unknown. Keep raw logs separately.
Normalize only verdicts and explicit state paths to common JSON, assigning
anonymous arm labels by a coin flip. Give both reviewers only blind/ and
obtain independent scores before revealing the key.

Property Scout 35ce3be0c32b2db896f17cb161ff702d1303c334 scout.portable.run
and Specular 17c64ad05a3e9980fe8f6cc075b54dddbde6099c scripts/tlc/run_model_check.sh
with the upstream setup_jars.py pair (TLC 1.8.0). This is a sanity check
on four authored development tasks. It cannot establish comparative quality.
