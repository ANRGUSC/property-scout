# Requirements-first queue

## Queue contract

After a stop, pending jobs drain and a stopped queue never reopens. The models
are small executable queues of capacity two with one worker. The stalled
alternative erroneously keeps the same pending count when asked to serve after
stop. The examples do not allow the scheduler to idle while draining, so the
drain claim is scoped to that choice.

From the folder containing this file, run the installed portable checker.

    property-scout init queue.db campaign.json --model drain --model stalled
    property-scout batch queue.db --name first --model drain --model stalled
    property-scout charter queue.db charter.json
    property-scout report queue.db -o stalled.html

The charter lists two API checks that these models leave open. The report
shows the last model, stalled. Both models are teaching fixtures.

The drain model verifies both properties. The stalled model violates drain
after stop, with a replayed lasso, while still verifying never-reopens.
