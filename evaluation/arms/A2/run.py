"""Check the deadline escrow kernel using the Python Stateright frontend."""
import ctypes as ct
from functools import cache
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import NamedTuple

sys.path.insert(0, str(Path(os.environ["SR_HOME"]) / "python"))
import stateright as sr

# Marshal fields explicitly. Rust State and Action have no guaranteed C layout.
BRIDGE = """
mod kernel;
use kernel::{State, Action::*, step};

fn encode(s: State) -> [u8; 7] {
    [s.time, s.buyer as u8, s.seller as u8, s.outcome,
     s.escrow, s.buyer_paid, s.seller_paid]
}

#[no_mangle]
pub extern "C" fn initial(out: &mut [u8; 7]) {
    *out = encode(State::default());
}

#[no_mangle]
pub extern "C" fn successors(x: &[u8; 7], out: &mut [[u8; 7]; 6]) -> u8 {
    let s = State { time:x[0], buyer:x[1]!=0, seller:x[2]!=0,
                    outcome:x[3], escrow:x[4], buyer_paid:x[5], seller_paid:x[6] };
    let mut mask = 0;
    for (i, a) in [Idle, Tick, BuyerFunds, SellerFunds, BuyerApproves, Refund]
                    .into_iter().enumerate() {
        if let Some(t) = step(true, s, a) {
            out[i] = encode(t);
            mask |= 1 << i;
        }
    }
    mask
}
"""
ACTIONS = ("Idle", "Tick", "BuyerFunds", "SellerFunds", "BuyerApproves", "Refund")
Wire = ct.c_uint8 * 7
Rows = Wire * len(ACTIONS)


class State(NamedTuple):
    time: int
    buyer: int
    seller: int
    outcome: int
    escrow: int
    buyer_paid: int
    seller_paid: int


def verify(lib):
    lib.initial.argtypes = [Wire]
    lib.initial.restype = None
    lib.successors.argtypes = [Wire, Rows]
    lib.successors.restype = ct.c_uint8
    start = Wire()
    lib.initial(start)

    @cache
    def edges(s):
        rows = Rows()
        mask = lib.successors(Wire(*s), rows)
        return tuple((a, State(*rows[i])) for i, a in enumerate(ACTIONS)
                     if mask & (1 << i))

    def enabled(s, action):
        return any(a == action for a, _ in edges(s))

    def funding(s):
        return all(enabled(s, a) == (s.outcome == 0 and s.time < 2 and not funded)
                   for a, funded in (("BuyerFunds", s.buyer), ("SellerFunds", s.seller)))

    def clock(s):
        # The allowable next times form a singleton, or the empty set at expiry.
        return {t.time for a, t in edges(s) if a == "Tick"} == (
            {s.time + 1} if s.time < 2 else set())

    def step_claim(name, predicate):
        return sr.ltl(name, sr.step(name, predicate).always())

    checks = [
        sr.invariant("Deposits equal escrow plus disbursements", lambda s:
            s.escrow + s.buyer_paid + s.seller_paid == 5 * (s.buyer + s.seller)),
        sr.invariant("Approval available exactly when open and fully funded", lambda s:
            enabled(s, "BuyerApproves") == (s.outcome == 0 and s.time < 2
                                            and s.buyer == 1 and s.seller == 1)),
        sr.invariant("Refund available exactly for expired unsettled deposits", lambda s:
            enabled(s, "Refund") == (s.outcome == 0 and s.time == 2
                                     and s.buyer + s.seller > 0)),
        sr.invariant("Each party can deposit exactly while open and unfunded", funding),
        sr.invariant("Approval transfers two units from buyer to seller", lambda s:
            s.outcome != 1 or (s.buyer_paid, s.seller_paid) == (3, 7)),
        sr.invariant("Refund returns each party its own deposit", lambda s:
            s.outcome != 2 or (s.buyer_paid, s.seller_paid) == (5*s.buyer, 5*s.seller)),
        step_claim("Outcome records the first settlement action", lambda s, a, t:
            t.outcome == (s.outcome or {"BuyerApproves": 1, "Refund": 2}.get(a, 0))),
        step_claim("Funding flags record deposit history", lambda s, a, t:
            (t.buyer, t.seller) == (s.buyer or a == "BuyerFunds",
                                    s.seller or a == "SellerFunds")),
        sr.invariant("Tick advances one unit until the deadline", clock),
        sr.invariant("Idle always stutters", lambda s:
            [t for a, t in edges(s) if a == "Idle"] == [s]),
    ]
    model = sr.Model([State(*start)], edges)
    report = model.check(*checks, backend="stateright-tl", mode="Terminal")
    answers = []
    for result in report.results:
        if result.verdict not in ("Verified", "Violated"):
            raise RuntimeError(result.reason)
        if result.trace is not None:
            model.replay(result.trace, report.mode)
        answers.append(dict(name=result.name, verdict=result.verdict))
    return answers


if __name__ == "__main__":
    source = Path(sys.argv[1]).resolve() / "model-check/src/kernel.rs"
    with tempfile.TemporaryDirectory() as tmp:
        bridge = Path(tmp) / "bridge.rs"
        bridge.write_text('#[path = ' + json.dumps(str(source), ensure_ascii=False) + ']\n' + BRIDGE)
        shared = Path(tmp) / "libbridge.so"
        subprocess.run(["rustc", "--edition=2021", "--crate-type=cdylib", "-O",
                        str(bridge), "-o", str(shared)], check=True)
        print(json.dumps(verify(ct.CDLL(str(shared)))))
