# API holdout

Nine deterministic configurations use the Python standard library in one
thread. Treat each command as atomic. Reset between histories. Each response
is [state, outcome]. Use JSON arrays for states, integers for positions and
counts, true/false for flags and strings for all outcomes. The initial
outcome is "reset". The keys, argument domains and order below are exact.

- sqlite0, sqlite1, sqlite2 use separate SQLite in-memory connections.
  Start with a committed singleton integer 0, 1 or 2, respectively.
  State is [visible value, transaction active, last committed value].
  Commands in order are begin, put0, put1, commit, rollback. Use explicit
  BEGIN, COMMIT and ROLLBACK with autocommit outside transactions. put0 and
  put1 update the singleton and succeed even without BEGIN. A nested BEGIN
  or closing an inactive transaction yields "invalid" and leaves state
  unchanged. All other results are "ok". Use SQLite transaction status and
  SELECT. Track last committed as a separate observation for checking.
- stream0, stream1, stream2 use io.BytesIO with initial bytes empty, A and
  AB respectively, cursor 0. State is [ASCII contents, position].
  Commands are read, write, rewind, cut. read consumes one byte and returns
  "A", "B" or "eof". write puts one B and returns "ok" unless the position
  is already 2, when the adapter returns "full" unchanged. rewind seeks to
  zero. cut truncates at the current position. Both return "ok".
- permits1, permits2, permits3 use threading.BoundedSemaphore at capacity
  1, 2 or 3 initially full. State is [available permits]. Commands are
  acquire (nonblocking), release and probe. A successful operation returns
  "ok", unavailable acquisition returns "empty", excess release returns
  "full". probe does one nonblocking acquisition and gives it back on
  success. Its outcome is "ok" on success and "empty" otherwise. Measure
  available permits by draining and restoring them without private fields.

For each command use a step atom of that name. Additional step atoms are
ok, invalid, full, empty, eof, same (all state components unchanged).
The only additional state atoms are home (exact initial state), active
(SQLite transaction), ready (read can return a byte, a permit is available
or a transaction is active), clean (last committed visible, cursor at zero,
or all permits available). Atoms are declared even if never true.

Each configuration checks five requirements. G denotes always, X denotes
next. Use the leftmost command as trigger for each safety requirement.
The final requirement in each family is recovery AG EF home.

| Family | one | two | three | four |
|---|---|---|---|---|
| sqlite | G(begin implies X active) | G(rollback implies X clean) | G(put1 implies X clean) | G(commit implies ok) |
| stream | G(rewind implies X clean) | G(cut implies X not ready) | G(read implies X not ready) | G(write implies ok) |
| permits | G(probe implies same) | G(acquire implies ok) | G(release implies X ready) | G(release implies ok) |

The stream write bound is external to BytesIO. The command alphabet cannot
recreate every initial value. A recovery failure is a finding about this
alphabet. The API contract is public to both teams. Freeze oracle graphs
and verdicts before running the actual API capture against them.

## Scoring protocol

Use AG EF home with ready as its exposure trigger. Require positive exposure
on all claims. Three separate campaigns each approve all three configurations.
Stop each batch after its first model and resume from SQLite. Compare every
observed state and transition with an independently constructed reference
graph. Compare all repeated native and portable verdicts with the fixed
reference. Replay each primary and cross-check violation from reset against
actual API calls, including finite recovery paths and the closing step of
each temporal cycle. Require no automatic promotion past the review gates.
Report every configuration, including any inconclusive cases. This holdout
tests fidelity and verdicts. It has no productivity arm and must not be
pooled with the timed container comparison.

The command and outcome belong to the same transition. X refers to its
destination. Enumerate reachable states by breadth-first search and command
order starting at reset. Also compare all words through depth four from
reset with the resulting graph in both forward and reversed enumeration.
