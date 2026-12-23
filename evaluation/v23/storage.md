# Storage and completion observations

Each capture enumerates every prefix of the stated client grammar. Counts include
the empty prefix. Each replay initializes fresh objects, measures the initial
state and records one outcome and one new observation per operation. All
declared facts occur in both configurations. Exceptions outside the listed
outcomes propagate. Histories end at the depth bound, even with pending work.
These are sequential scenarios. They do not test races, fairness or progress.

## SQLite

Each in-memory connection uses isolation_level=None and starts with an empty
table. The second configuration executes BEGIN before the common setup.
Setup opens outer_sp, inserts 1, opens inner_sp and inserts 2. All seven
actions can repeat through depth four (2,801 prefixes). They roll back to
or release either savepoint, insert 3, or call Connection.commit or
Connection.rollback. The last two can succeed as no-ops. The adapter
identifies missing savepoints by SQLite's exact English error message.
The connection's in_transaction flag and SELECT results expose transaction
activity and value membership. Multiplicity, savepoint names still live,
cross-connection visibility and durable storage are unobserved.

## asyncio.Queue

The queue starts empty with capacity one or two. All sequences through
seven put_nowait, get_nowait and task_done calls are included (3,280 prefixes).
Even early task_done calls are allowed. The adapter distinguishes QueueFull,
QueueEmpty and excess completion (ValueError). It measures empty and full
directly. For joined, a fresh join task runs on an otherwise idle asyncio
runner via asyncio.wait with timeout zero. The probe records immediate
completion and cancels and awaits any pending task before the next operation.
This depends on scheduling the probe before wait returns on the tested loop.
It does not measure eventual completion or keep long-lived waiters.
Run the synchronous adapter outside a running event loop.

## AnyIO memory object streams

An empty buffer has capacity one or two. Both endpoints start with one
additional clone. Through depth five (3,351 prefixes) send_nowait and
receive_nowait use the originals, even after local closure. Each endpoint
can close once in the client grammar. Clones affect lifetime only. Outcomes
distinguish WouldBlock, ClosedResourceError, BrokenResourceError on send
and EndOfStream on receive. Public statistics expose nonempty and full
buffers and whether each endpoint count is zero or two. Counts alone do
not identify which handle remains open. No blocking handoff, waiting
tasks, zero-capacity streams or payload ordering are tested.
