"""Run the original Python lesson transition functions with fresh probes.
The stock property closures are discarded without evaluation."""

import importlib.util
from unittest.mock import patch
from scout.engine import frontend
from scout.adapters import graph

LABS = [
    "counter",
    "mutex",
    "delivery",
    "election",
    "commit",
    "consensus",
    "framing",
    "repair",
]


def lesson(name, bug=False):
    f = frontend()
    import stateright as sr

    spec = importlib.util.spec_from_file_location("lessons_sr", f / "python/lab.py")
    lab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lab)

    class Captured(Exception):
        pass

    def intercept(model, *args, **kwargs):
        raise Captured(model)

    with patch.object(sr.Model, "check", intercept):
        try:
            lab.run(name, "stateright-tl", 0, bug, "Terminal")
        except Captured as e:
            model = e.args[0]
    state = {}
    step = {}
    roles = {}
    windows = []

    def prop(k, r, fn):
        roles[k] = r
        state[k] = fn

    def bit(k, r, mask):
        prop(k, r, lambda s: bool(s & mask))

    def act(k, r, word):
        roles[k] = r
        step[k] = lambda s, a, t: a.lstrip("+").startswith(word)

    step["work"] = lambda s, a, t: a.startswith("+")
    roles["work"] = "service"
    if name == "counter":
        for i in range(1, 4):
            prop("at" + str(i), "outcome" if i == 3 else "state", lambda s, i=i: s == i)
        act("increment", "event", "increment")
    elif name == "mutex":
        bit("inA", "peer", 1)
        bit("inB", "peer", 2)
        for k in "AB":
            act("enter" + k, "start", "enter " + k)
            act("leave" + k, "outcome", "leave " + k)
            windows.append(["enter" + k, "leave" + k])
    elif name == "delivery":
        prop("pending", "start", lambda s: s == 0)
        prop("received", "outcome", lambda s: s == 1)
        act("drop", "fault", "drop")
        act("deliver", "effect", "deliver")
    elif name == "election":
        for k, shift in zip("AB", [0, 3]):
            prop(
                "majority" + k,
                "peer",
                lambda s, shift=shift: ((s >> shift) & 7).bit_count() >= 2,
            )
            act("vote" + k, "event", "vote " + k)
        for i in range(3):
            bit("forA" + str(i), "state", 1 << i)
            bit("forB" + str(i), "state", 8 << i)
    elif name == "commit":
        prop("bothReady", "evidence", lambda s: (s & 3) == 3)
        bit("loggedYes", "evidence", 4)
        bit("loggedNo", "evidence", 8)
        bit("committed", "peer", 48)
        bit("aborted", "peer", 192)
        bit("down", "fault", 256)
        bit("restarted", "restore", 512)
        act("prepare", "start", "prepare")
        act("commit", "effect", "commit")
        act("abort", "effect", "abort")
        windows = [["down", "restarted"]]
    elif name == "consensus":
        bit("learned0", "peer", 64)
        bit("learned1", "peer", 128)
        bit("proposed0", "evidence", 256)
        bit("proposed1", "evidence", 512)
        prop("quorum0", "evidence", lambda s: (s & 7).bit_count() >= 2)
        act("accept", "start", "accept")
        act("learn", "effect", "learn")
    elif name == "framing":
        bit("inFlight", "start", 1)
        bit("damaged", "state", 2)
        bit("received", "outcome", 4)
        bit("ackReady", "evidence", 8)
        bit("done", "outcome", 16)
        bit("down", "fault", 64)
        bit("healed", "restore", 128)
        act("send", "event", "send frame")
        act("deliver", "effect", "deliver")
        act("rejected", "outcome", "reject CRC")
        prop("intact", "evidence", lambda s: not s & 2)
        windows = [["down", "healed"]]
    elif name == "repair":
        act("apply", "effect", "apply")
        act("ack", "outcome", "ack")
        prop("awaiting", "start", lambda s: s == 1)
        prop("complete", "outcome", lambda s: s == 2)
    else:
        raise ValueError(name)
    g = graph(model.initial, model.next, state, step)
    return g, dict(
        roles=roles,
        fair=["work"],
        windows=windows,
        sources=[
            "stateright-frontends/python/lab.py · run / successors / " + name,
            "One lesson instance. Work is the original class of plus-prefixed actions. Stock safe/goal queries were not used.",
        ],
    )
