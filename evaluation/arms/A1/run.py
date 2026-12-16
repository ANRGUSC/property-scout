"""One START, three prepare deliveries, three votes and three decisions.
Every queued packet is eligible. The ten-event bound includes START.
"""
import ctypes
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(os.environ.get('SR_HOME', HERE.parents[1] / 'stateright-frontends')) / 'python'))
import stateright as sr

IDS = b'CPQR'
PARTIES = (1, 2, 3)
EMPTY = (0, 0, 0, 0)


class Snapshot(NamedTuple):
    willing: tuple
    nodes: tuple
    pending: tuple
    started: tuple
    delivered: tuple
    reports: tuple
    steps: int
    honest: bool
    canonical: bool
    timely: bool
    accurate: bool


def update(values, index, value):
    return values[:index] + (value,) + values[index + 1:]


def decision(node):
    return node >> 7


def model(invoke):
    fresh = invoke(0, 0, 0, 0, 0, 0, 0) & 511
    initial = [
        Snapshot((False,) + choices, (fresh,) * 4, ((0, 0, 0, 0, 0),),
                 EMPTY, EMPTY, EMPTY, 0, True, True, True, True)
        for choices in itertools.product((False, True), repeat=3)
    ]

    def successors(s):
        if s.steps == 10:
            return
        for k, (src, dst, sent, tag, value) in enumerate(s.pending):
            pending = list(s.pending)
            pending.pop(k)
            raw = invoke(IDS[dst], s.willing[dst], s.nodes[dst], IDS[src],
                         tag, value, 1 if sent == 0 else 2)
            node, action = raw & 511, (raw >> 9) & 7
            wire = ((raw >> 12) & 255, raw >> 20)
            nodes = update(s.nodes, dst, node)
            started, delivered, reports = s.started, s.delivered, s.reports
            if sent == 0 or sent == 1:
                started = update(started, dst, 1)
            if sent in (2, 3) and dst == 0:
                delivered = update(delivered, src, sent - 1)
            if action in (1, 4, 5):
                pending.extend((dst, p, action, *wire) for p in PARTIES)
            if action in (2, 3):
                pending.append((dst, 0, action, *wire))
            if action in (6, 7):
                reports = update(reports, dst, action - 5)

            honest = s.honest and (sent != 1 or action == 2 + s.willing[dst])
            canonical = s.canonical and (action not in range(1, 6) or
                wire == ((1, 0), (2, 0), (2, 1), (3, 0), (3, 1))[action - 1])
            timely = s.timely and (all(delivered[1:]) or
                (not decision(nodes[0]) and action not in (4, 5)))
            accurate = s.accurate and (action not in (6, 7) or
                action - 5 == decision(node))
            label = 'START' if not sent else f'{chr(IDS[src])}->{chr(IDS[dst])} [{tag},{value}]'
            yield label, Snapshot(s.willing, nodes, tuple(sorted(pending)), started,
                                  delivered, reports, s.steps + 1,
                                  honest, canonical, timely, accurate)
    return sr.Model(initial, successors)


def properties():
    inv = sr.invariant
    return [
        inv('Coordinator commits iff everyone is willing when decided',
            lambda s: decision(s.nodes[0]) in (0, 1 + all(s.willing[1:]))),
        sr.ltl('Every participant reports within ten events',
               sr.atom('reported', lambda s: all(s.reports[1:])).eventually()),
        inv('Each participant decision agrees with the coordinator',
            lambda s: all(decision(n) in (0, decision(s.nodes[0])) for n in s.nodes[1:])),
        inv('No coordinator decision before all votes arrive', lambda s: s.timely),
        inv('Coordinator vote slots match delivered votes by sender',
            lambda s: all((s.nodes[0] >> (2*i-1)) & 3 == s.delivered[i] for i in PARTIES)),
        inv('Prepare elicits a vote matching willingness', lambda s: s.honest),
        inv('Every report reflects the local decision', lambda s: s.accurate),
        inv('Started flags reflect START and prepare deliveries',
            lambda s: tuple(n & 1 for n in s.nodes) == s.started),
        inv('Outgoing frames encode the announced plan', lambda s: s.canonical),
        sr.ltl('All nodes store a decision within ten events',
               sr.atom('decided', lambda s: all(decision(n) for n in s.nodes)).eventually()),
    ]


def main(repo):
    source = repo / 'protocols/two-phase-commit/src/transition.rs'
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        library = Path(tmp) / 'bridge.so'
        subprocess.run(['rustc', '--edition=2021', '--crate-type=cdylib',
                        HERE / 'bridge.rs', '-o', library], check=True,
                       env=dict(os.environ, TRANSITION_RS=str(source.resolve())))
        invoke = ctypes.CDLL(str(library)).invoke
        byte = ctypes.c_uint8
        invoke.argtypes = [byte, byte, ctypes.c_uint32, byte, byte, byte, byte]
        invoke.restype = ctypes.c_uint32
        report = model(invoke).check(*properties(), backend='stateright-tl', mode='Terminal')
        assert report.complete and all(r.verdict in ('Verified', 'Violated') for r in report.results)
        print(json.dumps([dict(name=r.name, verdict=r.verdict) for r in report.results]))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
