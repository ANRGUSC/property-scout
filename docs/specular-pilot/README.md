# Checking supplied models with Property Scout and Specular

## What each workflow does

[Specular's pinned guide](https://github.com/specular-org/Specular/blob/17c64ad05a3e9980fe8f6cc075b54dddbde6099c/README.md)
describes agent-led analysis, TLA+ generation, harness construction,
validation and confirmation. The artifacts pass between phases.
[The usage guide](https://github.com/specular-org/Specular/blob/17c64ad05a3e9980fe8f6cc075b54dddbde6099c/docs/Usage.md)
also supports importing existing models, persisting a CI baseline and
updating the model and harness when source changes. The initial baseline
is unverified. Phase time limits can start again on repair.

[Scout 2.3](https://github.com/ANRGUSC/property-scout/blob/35ce3be0c32b2db896f17cb161ff702d1303c334/README.md)
retains bounded requirements, models and review history. It also mines
candidate properties from observed graphs. Its portable checker accepts
universal temporal formulas over explicit state graphs. Mining and
checking an authored requirement are different tasks.

## What we measured

Only the common model-checking step ran. Both pinned projects were
invoked directly, [Scout's portable checker](https://github.com/ANRGUSC/property-scout/blob/35ce3be0c32b2db896f17cb161ff702d1303c334/scout/portable.py)
and [Specular's model checker script](https://github.com/specular-org/Specular/blob/17c64ad05a3e9980fe8f6cc075b54dddbde6099c/scripts/tlc/run_model_check.sh)
using its TLC backend. No agent simulation or proxy scoring. Neither
end-to-end agent workflow nor native Scout cross-checking ran.

The cases, budget and rubric were written and hashed before execution.
The common JSON supplies an initial state, a complete transition graph
and a state invariant. The identical graph includes optional stuttering,
implicit in Scout Tlc mode and explicit in each TLA+ successor set.
Each arm had one worker on the same CPU core and 60 wall seconds for
each of four cases, including checker startup. All eight jobs returned
within budget, once each. No held-out or repository evaluation data ran.

| Case | Scout portable | Specular TLC | Supplied prefix through first violation |
| --- | --- | --- | --- |
| A | Verified | Complete | None |
| B | Violated | Invariant violation | 0 → 1 → 2 |
| C | Verified | Complete | None |
| D | Violated | Invariant violation | 0 → 1 → 2 → 3 |

Specular's wrapper returned 12 on both reported invariant violations,
confirmed in each TLC log. Scout emitted a path with a repeating suffix.
The masking script translates both outputs to state IDs and cuts each
path at the first violating state. This presentation rule was selected
after inspecting the native formats. It preserves the supplied prefix
and omits post-violation steps. The resulting anonymous files are
byte-identical. No path was inferred from a graph to fill a missing
witness. Reviewers receive only blind/, with the random label key
kept separately. Two independent AI reviewers each scored X and Y 6/6 (four correct
verdicts plus two legal violation prefixes per arm). Both first derived
the expected results and shortest paths independently. X was Scout
and Y was Specular. No tie-breaking criterion was used.

Two passing cases concern mutually exclusive values of a single variable,
so even an implementation ignoring most transitions could satisfy them.
Two negative cases have simple chains. Agreement tests basic input
translation and check execution. It offers no comparative evidence on
discovery, authorship, source fidelity, editing effort, verification of
complex temporal goals or runtime efficiency.

## Complementary ideas to consider

1. Attach a source revision, harness mapping and reviewable abstraction
   assumptions to a Scout graph. Require a fresh fidelity check if any
   of those change, as in incremental model maintenance.
2. Carry Scout's requirement IDs, activation evidence and inconclusive
   outcomes alongside a Specular model check. Keep suggested obligations
   separate from requirements accepted by a reviewer.
3. Replay normalized traces through the source-bound harness before
   treating graph behavior as implementation evidence. Preserve the full
   traces and identify any stuttering removed in the presentation.

## Reproduction in a fresh Linux directory

Copy this directory to a fresh location outside the checkout. Retain all
files, including
blind/cases.json and blind/rubric.md. Use Python 3.11+, Bash, Git and
Java 21. The upstream JAR installer downloads and smoke-tests both
libraries. A fresh masking run may exchange labels X and Y.

```sh
git clone https://github.com/specular-org/Specular.git specular
git -C specular checkout --detach 17c64ad05a3e9980fe8f6cc075b54dddbde6099c
git clone https://github.com/ANRGUSC/property-scout.git scout-repo
git -C scout-repo checkout --detach 35ce3be0c32b2db896f17cb161ff702d1303c334
mkdir -p specular/lib
python specular/scripts/infra/setup_jars.py "$PWD/specular/lib"
sha256sum -c freeze.sha256
python run.py
python mask.py
```

The original execution used sparse public checkouts for the script,
runtime and Scout package. The script creates raw/{A,B,C,D}, with
generated model.py, Toy.tla and Toy.cfg, exit statuses and raw logs.
Run mask.py after the eight checks. It writes blind/X.json and blind/Y.json
and keeps the key outside blind/. Give reviewers only that folder.

If a checker cannot start, the runner records `launch-error` and retains
the diagnostic in its log. A missing TLC log or failed launch yields
`unknown` with no witness. Run `python -B -m unittest test_infrastructure`
to exercise synthetic failure cases without launching either checker.
