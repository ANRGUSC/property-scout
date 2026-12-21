# Check CPython's nonblocking queue operations

Run this using a virtual environment with Property Scout and matching Frontends
installed as described in [campaign guide](../../docs/campaign.md):

    python examples/asyncio-queue/reproduce.py "$(command -v property-scout)"

The harness calls unmodified asyncio.Queue methods, rebuilding a native queue
from each modeled snapshot and reading it back through its public API. It
compares native outcomes to FIFO tuple operations for put/get calls, including
full and empty attempts. The same contract applied to asyncio.LifoQueue yields
a counterexample, as expected: that class is specified to be LIFO.

This is limited to serial nonblocking operations with capacity two and two
concrete values. It does not verify arbitrary capacities, scheduling,
blocking, cancellation, task accounting, or concurrent execution. It supplies
an implementation-based adoption example rather than an industrial-scale
benchmark or a claim of Python implementation equivalence.
