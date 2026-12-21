# Blinded requirements pilot: Frontends vs. Property Scout

A single new synthetic finite scheduler was supplied to two independent
built-in coding sessions with no inherited conversation history. Both
received the same workload and requirements, were told not to inspect the
other arm, and used the same local Frontends binaries, requested reasoning
effort, checker resource caps, and invocation count. Arm A used the public
Frontends API alone; Arm B used the installed Scout campaign CLI on top of
Frontends. A separately computed finite oracle was kept outside both prompts
and adjudicated before publishing. The scale here is deliberately
small: graph sizes were 3, 1, 4 and 6 states.

| Setting | Accepted request eventually delivered | No duplicate delivery | Some path to delivery from each state |
|---|---|---|---|
| cedar | Verified | Verified | Verified |
| maple | Verified, trigger absent | Verified, first delivery absent | Violated |
| pine | Verified | Violated | Verified |
| birch | Violated | Verified | Verified |

Both arms matched 12/12 primary verdicts to the oracle and validated all three
counterexamples. Both recognized the unexercised acceptance in maple. Scout
put unexercised claims and counterexamples in its structured review queue; the
direct arm also created explicit exposure and replay evidence. There is **no
observed detection advantage** on this workload. Actual inference token totals,
dollar cost, and independent model identifiers weren’t exposed. The direct
solver used an invariant for R2; Scout used the equivalent global state
formula, and the direct arm included additional reachability queries. Checker
caps and call count were matched, not total semantic work or inference cost.
No general ranking, scalability conclusion or implementation claim follows.

## Reproduce the archived verdicts

Use a reference directory with the following pinned dependencies:

- stateright-frontends/ is the Frontends v0.3.0 checkout at
  94417d7d7a6c2ba6d3488f12ac5584562983e4d9.
- native/ contains the checksum-verified Linux release executables.
- installed/ is a virtual environment with the Scout draft installed from a wheel.

From this folder, point REF to that directory and put outputs somewhere writable:

    python -B oracle.py > /tmp/scout-oracle.json
    python -B direct.py --reference "$REF" --output /tmp/scout-arm-a.json
    python -B campaign.py --reference "$REF" --output-directory /tmp/scout-arm-b
    python -B adjudicate.py /tmp/scout-arm-a.json /tmp/scout-arm-b/receipt.json /tmp/scout-oracle.json

The scripts are portable copies of the solvers with paths and operational
details sanitized. The original solver receipts were independently adjudicated,
then the archived projection was regenerated with these copies and compared
byte-for-byte. No model call is needed for this replay. The fixture is now
public and no longer suitable as an unseen benchmark.

## Replay with Property Scout 2.1

CI uses the Linux Frontends v0.4.0 release. Pipe the adjudicator output
to `python verify_replay.py` to check the two pinned v0.4.0 binary digests
and every other field against the original v0.3.0 result. The original
pilot data remains unchanged.
