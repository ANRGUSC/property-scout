# Review a verification campaign offline

Generate the report while running a [campaign](campaign.md). From the repository root, with the matching native engines and Frontends checkout configured, run

```sh
property-scout campaign examples/requirements/campaign.json \
  --model drain --model stalled -o queue.json --html queue.html
```

If you already have a trusted result ledger, create the same report without the models or engines.

```sh
property-scout campaign-report queue.json -o queue.html
```

Open `queue.html` in a browser. It contains no JavaScript, remote assets or external links. You can use Tab and Enter to navigate, open the fingerprint disclosures and scroll wide tables. Treat the file as you would the JSON ledger. It can contain private requirement text, source references and trace observations.

## Follow the stalled queue

1. Select **Violated** in the **stalled** column, or choose the corresponding item in the review queue. The queue counts review reasons. Several reasons can lead to one check.
2. Read the requirement and the formula. Confirm the graph bounds, termination mode and fairness assumptions. Reachable hits count graph states or transitions where the trigger holds. A count above zero alone cannot establish exercise under fairness.
3. Find **Obligation failed** next to the stop action. For `always P`, the marker identifies a position where `P` is false. The **Formula** column evaluates the full claim starting at each row, so even a row before the stop can be false.
4. Follow the prefix once and the cycle indefinitely. In this model, serving after a stop can leave the queue nonempty forever. Slots identify outgoing edges. Slot `-1` represents a stutter. For an AG EF failure, the finite path ends where the goal cannot be reached, possibly at the initial state.
5. Check the requirement, evidence and graph digests under **SHA-256 fingerprints**. The **Provenance** link leads to the manifest digest, checker identities and limits.

The primary verdict remains visible alongside any independent cross-check or occurrence coverage probes. Probe paths index the JSON formula. For example, in `["always", ["implies", "stop", ["eventually", "empty"]]]`, path `[1, 2, 1]` selects `"empty"`. A vacuous occurrence means that the tested strengthening still held on this graph. Review the model, observer and requirement together before changing any of them.

The renderer displays recorded evidence. It neither authenticates the ledger nor replays the checks. Older ledgers may omit formulas, fairness declarations and observations. The report displays missing metadata as **Not recorded** and uses the raw backend path when available.
