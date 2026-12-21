# Check the compiled priority control

Run the [scheduler campaign](README.md) and check its state keys by replaying
every enabled history through five actions. Use Python 3.11+ and Rust 1.90
on Linux. Choose a new output directory. These commands compile and run the
local teaching example.

```sh
python -m examples.rust_campaign.fidelity priority-run
python -m scout assure priority-run/scheduler.db --run-id 1 \
  --model urgent --requirement priority --control regular \
  --fidelity priority-run/urgent.json \
  --control-fidelity priority-run/regular.json \
  -o priority-run/priority.json
```

The first command runs the original campaign, including its two verification
attempts and counterexample replays. Then it compiles [probe.rs](probe.rs)
against the archived, unchanged scheduler source. The probe receives just
a policy and an action sequence. It starts from the default state, applies
the sequence, and probes all three actions on copies of the resulting state
to learn which are enabled. No graph row controls the next action.

[Bounded fidelity](../../docs/fidelity.md) compares each live observation with
the staged graph and the corresponding full three-Boolean exporter key.
The reducer returns the successor state on success, so the raw event contains
the three fields. Each policy has 43 prefixes, including the empty history,
and 332 transition callbacks over two replays. Each callback reruns its
prefix from scratch, and the probe also tries each possible next step.

| Policy | Reachable states | Explicit edges | Fidelity | Priority requirement |
| --- | ---: | ---: | --- | --- |
| Urgent first | 6/6 | 11/11 | pass | Verified |
| Regular first | 5/5 | 9/9 | pass | Violated |

Inspect `observed_difference` in `priority.json`. Submit a regular job, submit
an urgent job, then dispatch. The urgent-first policy serves the urgent job
and leaves the regular slot filled. The control serves the regular job and
leaves the urgent slot filled. This is a shortest distinguishing schedule.

With the portable backend both history checks and the expected verdict
change pass. Overall assurance stays `unknown` because backend agreement
requires a second checker. To check agreement, first
[configure Frontends](../../evaluation/conformance.md), then run

```sh
python -m examples.rust_campaign.fidelity priority-dual --backend dual
python -m scout assure priority-dual/scheduler.db --run-id 1 \
  --model urgent --requirement priority --control regular \
  --fidelity priority-dual/urgent.json \
  --control-fidelity priority-dual/regular.json \
  --fail-on-review -o priority-dual/priority.json
```

The dual mechanical check can pass while human gates remain inconclusive.
The results cover this serial, two-slot reducer with the stated bounds.
The probe and exporter call the same implementation, so an error in the
shared implementation can agree on both paths. The separate priority
requirement checks which policy serves a waiting urgent job first.
