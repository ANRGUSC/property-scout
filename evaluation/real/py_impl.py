"""Batch replay over deques, ordered dictionaries and binary heaps."""

import heapq
import json
import sys
from collections import OrderedDict, deque


def replay(line: str) -> str:
    policy, size, events = line.split()
    order, overflow = policy.split("_")
    capacity = int(size)

    if order in ("fifo", "lifo"):
        queue = deque()
        insert = queue.append if order == "fifo" else queue.appendleft
        first, last = queue.popleft, queue.pop
        snapshot = lambda: list(queue)
    elif order == "refresh":
        queue = OrderedDict()
        insert = queue.setdefault
        first = lambda: queue.popitem(last=False)[0]
        last = queue.popitem
        snapshot = lambda: list(queue)
    elif order in ("ascending", "descending"):
        # The heap root is the next item to take. Evicting the opposite
        # extreme requires finding one copy of the largest priority.
        queue = []
        sign = 1 if order == "ascending" else -1

        def insert(key):
            heapq.heappush(queue, sign * ord(key))

        def first():
            return chr(sign * heapq.heappop(queue))

        def last():
            queue.remove(max(queue))
            heapq.heapify(queue)

        def snapshot():
            return [chr(sign * priority) for priority in sorted(queue)]
    else:
        raise ValueError(order)

    evict = {"front": first, "back": last, "reset": queue.clear, "reject": None}[overflow]
    removed = None
    for event in "" if events == "-" else events:
        removed = None
        if event == "T":
            if queue:
                removed = first()
        elif event == "X":
            queue.clear()
        elif event in "ABC":
            if order == "refresh" and event in queue:
                queue.move_to_end(event)
                continue
            if len(queue) == capacity:
                if evict is None:
                    continue
                evict()
            insert(event)
        else:
            raise ValueError(event)
    return json.dumps([snapshot(), removed], separators=(",", ":")) + "\n"


if __name__ == "__main__":
    sys.stdout.writelines(map(replay, sys.stdin))
