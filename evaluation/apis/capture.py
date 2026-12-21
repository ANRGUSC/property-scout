"""Replay histories on fresh standard-library objects and record reachable edges."""

from collections import deque
from contextlib import closing
from io import BytesIO
from itertools import product
import sqlite3
from threading import BoundedSemaphore


def _sqlite(initial, commands):
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        db.execute("CREATE TABLE singleton (value INTEGER NOT NULL)")
        db.execute("INSERT INTO singleton VALUES (?)", (initial,))

        def value():
            return db.execute("SELECT value FROM singleton").fetchone()[0]

        committed = value()
        outcome = "reset"
        for command in commands:
            outcome = "ok"
            if command in ("put0", "put1"):
                db.execute("UPDATE singleton SET value = ?", (int(command[-1]),))
            else:
                active = db.in_transaction
                try:
                    db.execute(command.upper())
                except sqlite3.OperationalError:
                    # Surface unexpected SQL failures, even during a replay.
                    if active != (command == "begin"):
                        raise
                    outcome = "invalid"
            if not db.in_transaction:
                committed = value()
        return [[value(), db.in_transaction, committed], outcome]


def _stream(initial, commands):
    with BytesIO(initial) as stream:
        outcome = "reset"
        for command in commands:
            outcome = "ok"
            if command == "read":
                outcome = stream.read(1).decode("ascii") or "eof"
            elif command == "write":
                if stream.tell() == 2:
                    outcome = "full"
                else:
                    stream.write(b"B")
            elif command == "rewind":
                stream.seek(0)
            elif command == "cut":
                stream.truncate()
        return [[stream.getvalue().decode("ascii"), stream.tell()], outcome]


def _available(permits):
    count = 0
    try:
        while permits.acquire(blocking=False):
            count += 1
    finally:
        for _ in range(count):
            permits.release()
    return count


def _permits(capacity, commands):
    permits = BoundedSemaphore(capacity)
    outcome = "reset"
    for command in commands:
        outcome = "ok"
        if command == "release":
            try:
                permits.release()
            except ValueError:
                outcome = "full"
        elif not permits.acquire(blocking=False):
            outcome = "empty"
        elif command == "probe":
            permits.release()
    return [[_available(permits)], outcome]


_SQL = ("begin", "put0", "put1", "commit", "rollback")
_STREAM = ("read", "write", "rewind", "cut")
_PERMITS = ("acquire", "release", "probe")
_CONFIGS = {
    "sqlite0": (_sqlite, 0, _SQL),
    "sqlite1": (_sqlite, 1, _SQL),
    "sqlite2": (_sqlite, 2, _SQL),
    "stream0": (_stream, b"", _STREAM),
    "stream1": (_stream, b"A", _STREAM),
    "stream2": (_stream, b"AB", _STREAM),
    "permits1": (_permits, 1, _PERMITS),
    "permits2": (_permits, 2, _PERMITS),
    "permits3": (_permits, 3, _PERMITS),
}


def observe(name, commands):
    """Return [final observed state, last outcome] after a fresh reset."""
    replay, initial, alphabet = _CONFIGS[name]
    commands = tuple(commands)
    for command in commands:
        if command not in alphabet:
            raise ValueError(f"Unknown {name} command: {command!r}")
    return replay(initial, commands)


def _check_histories(name, alphabet, initial, edges):
    transitions = {(tuple(src), cmd): (dst, result) for src, cmd, dst, result in edges}
    words = [word for n in range(5) for word in product(alphabet, repeat=n)]
    for histories in (words, reversed(words)):
        for word in histories:
            state, outcome = initial, "reset"
            for command in word:
                state, outcome = transitions[tuple(state), command]
            actual = observe(name, word)
            if actual != [state, outcome]:
                raise AssertionError(
                    f"{name} {word}: observed {actual!r}, graph gave {[state, outcome]!r}"
                )


def capture(name):
    """Explore in BFS order using one shortest reset history per source state."""
    alphabet = _CONFIGS[name][2]
    initial, _ = observe(name, ())
    queue = deque([(initial, ())])
    seen = {tuple(initial)}
    edges = []
    while queue:
        state, history = queue.popleft()
        for command in alphabet:
            word = history + (command,)
            target, outcome = observe(name, word)
            edges.append([state, command, target, outcome])
            if tuple(target) not in seen:
                seen.add(tuple(target))
                queue.append((target, word))
    _check_histories(name, alphabet, initial, edges)
    return {"initial": initial, "commands": list(alphabet), "edges": edges}
