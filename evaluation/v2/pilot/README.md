# Replay the paired pilot

The [protocol](../PILOT.md) fixes the held-out tasks. The four scripts preserve
the solvers' checking logic, checkpoint formats and replay steps. The wrapper
starts a fresh process for each pause, resume and audit, then invokes the
[separate scorer](../score.py) on the resulting JSON arrays.

## Run from a checkout

Use Linux or a similar POSIX environment with Python 3.11+, venv and Git.
Use a full clone with commit `65786c2ce780295100743848bf5ad63809bfb687`
available. Set up [both native engines](../../../README.md) and point
`SR_HOME` at Stateright Frontends revision
`94417d7d7a6c2ba6d3488f12ac5584562983e4d9`. Put both engine executables on
`PATH` or set `SCOUT_ENGINE` and `SCOUT_UPSTREAM` to their paths.

Use the supplied 2.0.0rc1 wheel, or build a wheel from the RC checkout using
a local Python environment with the build dependencies in `pyproject.toml`.

```sh
work=$(mktemp -d)
python -m pip wheel --no-index --no-deps --no-build-isolation -w "$work" .
python evaluation/v2/pilot/replay.py "$work/replay" \
  --wheel "$work"/property_scout-2.0.0rc1-*.whl
```

The wrapper installs the wheel into a new environment offline. If the RC wheel
is already installed in the invoking virtual environment, omit `--wheel`.
Every replay needs an unused destination. No downloads or uploads are required.

## Inspect the evidence

| Arm | Solver | Pause and resume |
|---|---|---|
| [A](A/solve.py) | Direct Frontends wire client | Saves each native batch and replays witnesses |
| [B](B/solve.py) | Original Scout for LTL and a solver-written reverse reachability check | Loads per-configuration checkpoints |
| [C](C/solve.py) | RC batch runner, native and portable | Checks persisted batch history across processes |
| [D](D/solve.py) | RC projects, native and portable | Audits the partial handoff before resuming and checks it again after completion |

The wrapper extracts B from a local Git archive with site packages disabled.
C and D run with Python isolated mode in separate working directories.
Each arm sees the same freshly exported inputs. Each writes `results.json`,
`replay.log` and its own evidence directory. A and B run a single primary
pass. C and D use the RC's repeat and sensitivity checks. The solver budgets
and timeouts differ. Retain the entire destination locally for inspection.

At the destination root, `provenance.json` identifies the solvers, native engines,
legacy commit and supplied wheel by digest. Compare `score.json` with the
[recorded aggregate](score.json). The score covers all 60 decisions per arm.
Any missing, incorrect or inconclusive decision fails the replay. The output
omits wall times, which depend on the host. This procedure replays scripts and
saved evidence checks. It cannot reproduce the original solver authors'
reasoning, independent reviewer judgment, or measure a productivity advantage.
