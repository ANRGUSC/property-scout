"""Reference checks using action replay, simple graph walks, and permutations."""

from itertools import combinations, permutations
from math import comb


def _fail_if(condition, message):
    if condition:
        raise ValueError(message)


def _row_values(graph, initial, advance):
    """Replay every graph edge and verify that merged prefixes agree."""
    values = dict.fromkeys(graph["initial"], initial)
    pending = list(values)
    for source in pending:
        for edge in graph["rows"][source]["actions"]:
            target = edge["to"]
            result = advance(values[source], edge["name"])
            if target in values:
                _fail_if(values[target] != result, "histories disagree at a merged state")
            else:
                values[target] = result
                pending.append(target)
    return values


def _truth(graph, state, atom, expectation):
    _fail_if((atom in graph["rows"][state]["truth"]) != expectation,
             f"state {state} disagrees with replay for {atom}")


def _eventual(graph, goal):
    """Repeatedly mark states whose every next step leads to a marked state."""
    good = {i for i, row in enumerate(graph["rows"]) if goal in row["truth"]}
    while True:
        expanded = {
            i for i, row in enumerate(graph["rows"])
            if row["actions"] and all(edge["to"] in good for edge in row["actions"])
        } | good
        if expanded == good:
            return all(root in good for root in graph["initial"])
        good = expanded


def _can_finish(graph, start, goal):
    seen = {start}
    pending = [start]
    for source in pending:
        row = graph["rows"][source]
        if goal in row["truth"]:
            return True
        for edge in row["actions"]:
            if edge["to"] not in seen:
                seen.add(edge["to"])
                pending.append(edge["to"])
    return False


def scheduler_reference(graph):
    def advance(status, name):
        event, job = name.split()
        index = int(job) - 1
        _fail_if(not 0 <= index < len(status), "unknown scheduler job")
        previous, following = {"launch": (0, 1), "finish": (1, 2)}[event]
        _fail_if(status[index] != previous, "launch/finish out of order")
        return status[:index] + (following,) + status[index + 1:]

    values = _row_values(graph, (0, 0, 0), advance)
    running = [s.count(1) for s in values.values()]
    for state, status in values.items():
        _truth(graph, state, "within_worker_limit", status.count(1) <= 2)
        _truth(graph, state, "at_worker_limit", status.count(1) == 2)
        _truth(graph, state, "all_jobs_complete", status == (2, 2, 2))
    peak = max(running)
    # With independent jobs and no ordering constraints, all assignments with
    # k running jobs are reachable below the admission cap.
    expected_assignments = sum(comb(3, k) * 2 ** (3 - k) for k in range(peak + 1))
    _fail_if(len(set(values.values())) != expected_assignments
             or len(values) != expected_assignments, "incomplete scheduler assignments")
    for row_id, status in values.items():
        expected = {f"finish {i}" for i, phase in enumerate(status, 1) if phase == 1}
        if status.count(1) < peak:
            expected.update(f"launch {i}" for i, phase in enumerate(status, 1) if phase == 0)
        actual = [edge["name"] for edge in graph["rows"][row_id]["actions"]]
        _fail_if(sorted(actual) != sorted(expected), "incomplete scheduler choices")
    return {
        "claims": {"worker-limit": peak <= 2,
                   "scheduler-finishes": _eventual(graph, "all_jobs_complete")},
        "details": {"peak_running": peak,
                    "states_over_worker_limit": sum(k > 2 for k in running),
                    "states_at_worker_limit": running.count(2)},
    }


def queue_reference(graph):
    def advance(position, name):
        sent, received, phase = position
        operation, *args = name.split()
        if operation == "put":
            _fail_if(int(args[0]) != sent + 1 or sent == 3, "invalid publication sequence")
            sent += 1
        elif operation == "take":
            _fail_if(int(args[0]) != received + 1 or received == sent or phase == "waiting",
                     "invalid queue delivery")
            received += 1
        elif operation == "pause":
            _fail_if(phase != "ready" or sent == received, "invalid pause")
            phase = "waiting"
        else:
            _fail_if(operation not in {"wait", "resume"} or phase != "waiting",
                     "invalid maintenance action")
            if operation == "resume":
                phase = "resumed"
        return sent, received, phase

    values = _row_values(graph, (0, 0, "ready"), advance)
    filling = [sent - received for sent, received, _ in values.values()]
    for state, (sent, received, phase) in values.items():
        _truth(graph, state, "fifo_within_capacity", sent - received <= 2)
        _truth(graph, state, "all_items_delivered", received == 3)
        _truth(graph, state, "waiting", phase == "waiting")
    goal = "all_items_delivered"
    traps = {i for i in values if not _can_finish(graph, i, goal)}
    waiting = {i for i, (_, _, phase) in values.items() if phase == "waiting"}
    return {
        "claims": {"queue-fifo-capacity": max(filling) <= 2,
                   "delivery-remains-possible": not traps,
                   "delivery-is-inevitable": _eventual(graph, goal)},
        "details": {"peak_buffer": max(filling), "trap_states": len(traps),
                    "waiting_states": len(waiting), "waiting_trap_states": len(traps & waiting)},
    }


def _linearizable(ops):
    """Try every total order respecting real-time precedence."""
    precedence = {(i, j) for i, left in enumerate(ops)
                  for j, right in enumerate(ops) if left["end"] < right["start"]}
    for order in permutations(range(len(ops))):
        ranks = {op: rank for rank, op in enumerate(order)}
        if any(ranks[left] > ranks[right] for left, right in precedence):
            continue
        revision = 0
        for index in order:
            op = ops[index]
            if op["op"] == "write":
                revision = op["value"]
            elif op["value"] != revision:
                break
        else:
            return True
    return False


def _read_history(names):
    """Decode the public call/return labels independently of the exporter map."""
    pending = {}
    operations = []
    schedule = []
    for timestamp, name in enumerate(names):
        subject, event, key, *value = name.split()
        writer = subject in {"write", "apply"}
        schedule.append(writer)
        if subject not in {"write", "read"}:
            continue
        client = 0 if writer else 1
        if event == "call":
            _fail_if(client in pending, "overlapping calls in one client")
            pending[client] = (timestamp, key)
        else:
            start, invoked = pending.pop(client)
            _fail_if(invoked != key or event != "return", "return does not match call")
            operations.append(dict(client=client, start=start, end=timestamp,
                                   op=subject, value=int(key if writer else value[0])))
    _fail_if(bool(pending) or len(operations) != 4, "unfinished document history")
    return tuple(i for i, writer in enumerate(schedule) if writer), operations


def document_reference(graph):
    pending = [(start, ()) for start in graph["initial"]]
    paths = {}
    schedules = set()
    overlapping_old_reads = None
    while pending:
        source, path = pending.pop()
        edges = graph["rows"][source]["actions"]
        _fail_if(len(path) > 12, "document schedule exceeded its stated operation count")
        _truth(graph, source, "operations_complete", len(path) == 12)
        if edges:
            for slot, edge in enumerate(edges):
                pending.append((edge["to"], path + ((slot, edge["name"], edge["to"]),)))
            continue
        schedule, operations = _read_history([step[1] for step in path])
        _fail_if(schedule in schedules, "duplicate document schedule")
        schedules.add(schedule)
        valid = _linearizable(operations)
        paths[path] = (operations, valid)
        if valid and overlapping_old_reads is None and any(
            read["op"] == "read" and write["op"] == "write"
            and read["start"] < write["end"] < read["end"]
            and read["value"] < write["value"]
            for read in operations for write in operations
        ):
            overlapping_old_reads = dict(actions=[step[1] for step in path], operations=operations)
    _fail_if(schedules != set(combinations(range(12), 6)), "incomplete document interleavings")
    violated = sum(not valid for _, valid in paths.values())
    return {
        "claims": {"operations-complete": _eventual(graph, "operations_complete"),
                   "register-linearizable": violated == 0},
        "details": {"complete_schedules": len(paths), "violated": violated,
                    "linearizable": len(paths) - violated,
                    "legal_overlapping_old_read": overlapping_old_reads},
    }, paths
