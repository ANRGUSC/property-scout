#!/usr/bin/env python3
"""Ranked safety checks for deadline-enabled escrow, with no fairness."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import stateright as sr
from scout.generate import generate

# Frozen discover() result from the clean kernel only.
API = dict(kind="reducer", path="model-check/src/kernel.rs", line=11,
           function="step", state="State", enum="Action",
           actions="Idle Tick BuyerFunds SellerFunds BuyerApproves Refund".split(),
           fields=dict(time="u8", buyer="bool", seller="bool", outcome="u8",
                       escrow="u8", buyer_paid="u8", seller_paid="u8"),
           flag="deadline", scenarios=["off", "on"])


def decode(row):
    # Scout suppresses zero and false. Keep all observed nonzero values,
    # including balances outside the original observation vocabulary.
    values = dict.fromkeys(API["fields"], 0)
    for label in row["truth"]:
        key, val = label.split("=")
        values[key] = 1 if val == "true" else int(val)
    return SimpleNamespace(**values)


def check(graph):
    rows = graph["rows"]
    states = list(map(decode, rows))
    edges = [[(a["name"], a["to"]) for a in r["actions"]] for r in rows]
    model = sr.Model(graph["initial"], edges.__getitem__)

    def state(name, test):
        return sr.invariant(name, lambda i: test(states[i], dict(edges[i])))

    def transition(name, test):
        atom = sr.step(name, lambda i, a, j: test(states[i], a, states[j]))
        return sr.ltl(name, atom.always())

    parties = {"BuyerFunds": "buyer", "SellerFunds": "seller"}

    # Generalize Scout's enabled-action relations to exact eligibility.
    def funding(s, enabled):
        return all((action in enabled) ==
                   (s.time < 2 and s.outcome == 0 and not getattr(s, party))
                   for action, party in parties.items())

    # Strengthen the shortlist's funding precedence to persistent provenance.
    def deposits(s, action, t):
        return all(getattr(t, field) == (getattr(s, field) or action == event)
                   for event, field in parties.items())

    def ticks(s, enabled):
        return ({states[enabled["Tick"]].time} if "Tick" in enabled else set()) == (
            {s.time + 1} if s.time < 2 else set())

    props = [
        state("Escrow and payouts conserve deposited funds",
              lambda s, e: s.escrow + s.buyer_paid + s.seller_paid == 5 * (s.buyer + s.seller)),
        state("Refund available exactly for unresolved deposits at expiry",
              lambda s, e: ("Refund" in e) == (s.time == 2 and s.outcome == 0 and s.buyer + s.seller > 0)),
        state("Approval available exactly for fully funded open trades",
              lambda s, e: ("BuyerApproves" in e) == (s.time < 2 and s.outcome == 0 and s.buyer + s.seller == 2)),
        state("Only missing deposits are available while open", funding),
        # Scout's two refund dependencies expressed as one distribution rule.
        state("Refund restores each contributor's own deposit",
              lambda s, e: s.outcome != 2 or (s.buyer_paid, s.seller_paid) == (5*s.buyer, 5*s.seller)),
        state("Approved trade pays buyer three and seller seven",
              lambda s, e: s.outcome != 1 or (s.buyer_paid, s.seller_paid) == (3, 7)),
        transition("Outcome records the first settlement action permanently",
                   lambda s, a, t: t.outcome == (s.outcome or {"BuyerApproves": 1, "Refund": 2}.get(a, 0))),
        transition("Funding flags record each party's deposit history", deposits),
        state("Tick advances one unit up to the deadline", ticks),
        sr.invariant("Idle is always a self-loop", lambda i: ("Idle", i) in edges[i]),
    ]
    report = model.check(*props, mode="Terminal")
    return [dict(name=r.name, verdict=r.verdict) for r in report.results]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        graph, _, _ = generate(Path(sys.argv[1]), API, "on", Path(tmp))
        print(json.dumps(check(graph)))
