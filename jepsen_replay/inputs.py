"""Strict reader for the recorded Porcupine etcd format, ordered by log position."""
from dataclasses import dataclass
import re
from pathlib import Path
import hashlib

REV = '97cd067defd99df172053ba7f4ca5bbae57fe446'
ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Op:
    start: int
    end: int
    kind: str
    x: int
    y: int
    status: str


def parse(raw):
    active, ops = {}, []
    lines = raw.splitlines()
    for k, line in enumerate(lines):
        m = re.fullmatch(r"INFO\s+jepsen\.util\s+-\s+(\d+)\s+:(invoke|info|fail|ok)\s+:(read|write|cas)\s+(.+)", line)
        if not m:
            raise ValueError(f"unrecognized event at line {k+1}")
        client, typ, kind, arg = m.groups()
        if typ == 'invoke':
            if client in active:
                raise ValueError("overlapping calls from the same process")
            valid = {"read": "nil", "write": r"\d+", "cas": r"\[\d+ \d+\]"}
            if not re.fullmatch(valid[kind], arg):
                raise ValueError("bad arguments")
            active[client] = k, kind, arg
            continue
        if client not in active:
            raise ValueError("orphan response")
        begin, call, inp = active.pop(client)
        if call != kind:
            raise ValueError("operation mismatch")
        end = k
        if arg == ":timed-out":
            if typ != ("fail" if kind == "read" else "info"):
                raise ValueError("unrecognized timeout")
            typ = "unknown"
            if kind != "read":
                end = len(lines)
        elif kind == "read":
            if typ != "ok" or not re.fullmatch(r"(nil|\d+)", arg):
                raise ValueError("bad read response")
        elif inp != arg or (typ != "ok" and not (kind == "cas" and typ == "fail")):
            raise ValueError("bad mutation response")
        x = y = -1
        if kind == "read":
            x = int(arg) if arg.isdecimal() else -1
        elif kind == "write":
            x = int(inp)
        else:
            x, y = map(int, inp[1:-1].split())
        ops.append(Op(begin, end, kind, x, y, typ))
    if active or not ops:
        raise ValueError("unmatched or empty history")
    return sorted(ops, key=lambda op: op.start)


def packet(ops):
    """Lossless with respect to the real-time partial order and result constraints."""
    tokens = []
    for i, op in enumerate(ops):
        x = str(op.x) if op.x >= 0 else "n"
        token = {"read": "r"+x, "write": "w"+x,
                 "cas": ("f" if op.status == "fail" else "c")+x+str(op.y)}[op.kind]
        overlap = sum(o.start < op.end for o in ops[i+1:])
        if op.status == "unknown":
            token = "?" if op.kind == "read" else "?" + token
        elif overlap:
            token += "+"+str(overlap)
        tokens.append(token)
    return " ".join(tokens)


def cases(directory):
    docs = []
    for i in range(103):
        path = directory / f"etcd_{i:03d}.log"
        raw = path.read_bytes()
        if i == 95 and not raw:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        docs.append((digest, path.name, parse(raw.decode())))
    if len(docs) != 102 or len(set(d for d, _, _ in docs)) != 102:
        raise ValueError("unexpected dataset")
    return sorted(docs)


if __name__ == "__main__":
    import sys
    for i, (_, _, ops) in enumerate(cases(Path(sys.argv[1])), 1):
        print(f"{i:03d}", packet(ops))
