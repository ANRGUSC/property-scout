# Requirements-first queue

## Queue contract

After a stop, pending jobs drain; a stopped queue never reopens. The models
are small executable queues of capacity two with one worker. The stalled
alternative erroneously keeps the same pending count when asked to serve after
stop. The examples do not allow the scheduler to idle while draining, so the
drain claim is scoped to that choice.

After installing Scout and matching Frontends, run from the repository root:

    python examples/requirements/build.py
    property-scout campaign examples/requirements/campaign.json --model drain --model stalled -o queue-ledger.json

The drain model verifies both properties. The stalled model violates drain
after stop, with a replayed lasso, while still verifying never-reopens. Both
are teaching fixtures, not evidence about an external deployed queue.
