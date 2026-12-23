"""Bounded observations of three installed implementations. See storage.md."""

import asyncio
import sqlite3
from contextlib import ExitStack, closing, suppress

import anyio

from .capture import capture


def _record(path, observe, execute):
    initial = observe()
    history = []
    for action in path:
        event = execute(action)
        history.append(([event], observe()))
    return initial, history


def _facts(**flags):
    return [name for name, value in flags.items() if value]


def _bounded(actions, depth, replay, states, steps):
    graph = capture(actions, depth, replay, cap=5000)
    declared = {**dict.fromkeys(states.split(), "state"), **dict.fromkeys(steps, "step")}
    if not graph["atoms"].items() <= declared.items():
        raise ValueError("unexpected observation")
    graph["atoms"] = declared
    return graph


def sqlite_case(variant: bool):
    statements = {
        "rollback_outer": "ROLLBACK TO outer_sp",
        "rollback_inner": "ROLLBACK TO inner_sp",
        "release_outer": "RELEASE outer_sp",
        "release_inner": "RELEASE inner_sp",
        "insert": "INSERT INTO t VALUES (3)",
    }
    actions = (*statements, "commit", "rollback")
    steps = [a + "_ok" for a in actions]
    steps.extend(a + "_missing" for a in statements if a != "insert")

    def replay(path):
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            db.execute("CREATE TABLE t (value INTEGER)")
            if variant:
                db.execute("BEGIN")
            db.execute("SAVEPOINT outer_sp")
            db.execute("INSERT INTO t VALUES (1)")
            db.execute("SAVEPOINT inner_sp")
            db.execute("INSERT INTO t VALUES (2)")

            def observe():
                values = {v for v, in db.execute("SELECT value FROM t")}
                return _facts(in_transaction=db.in_transaction, has_one=1 in values,
                              has_two=2 in values, has_three=3 in values)

            def execute(action):
                if action == "commit":
                    db.commit()
                elif action == "rollback":
                    db.rollback()
                else:
                    try:
                        db.execute(statements[action])
                    except sqlite3.OperationalError as exc:
                        if str(exc) != "no such savepoint: " + statements[action].split()[-1]:
                            raise
                        return action + "_missing"
                return action + "_ok"

            return _record(path, observe, execute)

    return _bounded(actions, 4, replay, "in_transaction has_one has_two has_three", steps)


async def _joined(queue):
    probe = asyncio.create_task(queue.join())
    try:
        await asyncio.wait({probe}, timeout=0)
        if probe.done():
            probe.result()
            return True
        return False
    finally:
        if not probe.done():
            probe.cancel()
            with suppress(asyncio.CancelledError):
                await probe


def queue_case(variant: bool):
    with asyncio.Runner() as runner:
        def replay(path):
            queue = asyncio.Queue(maxsize=2 if variant else 1)

            def observe():
                return _facts(empty=queue.empty(), full=queue.full(),
                              joined=runner.run(_joined(queue)))

            def execute(action):
                if action == "put":
                    try:
                        queue.put_nowait(1)
                    except asyncio.QueueFull:
                        return "put_full"
                elif action == "get":
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        return "get_empty"
                else:
                    try:
                        queue.task_done()
                    except ValueError:
                        return "done_excess"
                return action + "_ok"

            return _record(path, observe, execute)

        return _bounded(("put", "get", "done"), 7, replay, "empty full joined",
                        "put_ok put_full get_ok get_empty done_ok done_excess".split())


def stream_case(variant: bool):
    closes = ("close_sender", "close_receiver", "close_sender_clone", "close_receiver_clone")

    def actions(path):
        return ("send", "receive", *(name for name in closes if name not in path))

    def replay(path):
        with ExitStack() as stack:
            sender, receiver = anyio.create_memory_object_stream(2 if variant else 1)
            endpoints = (sender, receiver, sender.clone(), receiver.clone())
            handles = dict(zip(closes, endpoints, strict=True))
            for handle in endpoints:
                stack.enter_context(handle)

            def observe():
                stats = sender.statistics()
                return _facts(buffered=stats.current_buffer_used > 0,
                              at_capacity=stats.current_buffer_used == stats.max_buffer_size,
                              no_senders=stats.open_send_streams == 0,
                              no_receivers=stats.open_receive_streams == 0,
                              two_senders=stats.open_send_streams == 2,
                              two_receivers=stats.open_receive_streams == 2)

            def execute(action):
                if action in handles:
                    handles[action].close()
                    return action
                try:
                    if action == "send":
                        sender.send_nowait(1)
                        return "sent"
                    receiver.receive_nowait()
                    return "received"
                except anyio.WouldBlock:
                    return action + "_blocked"
                except anyio.ClosedResourceError:
                    return action + "_closed"
                except anyio.BrokenResourceError:
                    if action != "send":
                        raise
                    return "send_broken"
                except anyio.EndOfStream:
                    if action != "receive":
                        raise
                    return "receive_end"

            return _record(path, observe, execute)

    steps = "sent send_blocked send_closed send_broken received receive_blocked receive_closed receive_end"
    return _bounded(actions, 5, replay,
                    "buffered at_capacity no_senders no_receivers two_senders two_receivers",
                    (*steps.split(), *closes))
