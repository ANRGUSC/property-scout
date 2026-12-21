"""Check the capture directly, without a graph evaluator or reference graph."""

import unittest
from collections import deque
from unittest.mock import patch

if __package__:
    from . import capture
else:
    import capture


class CaptureTests(unittest.TestCase):
    def test_raw_traces(self):
        # Climb through overflow, then drain through underflow, ticking at
        # each length. This visits every command at every observable length.
        for n in range(1, 49):
            with self.subTest(capacity=n):
                graph = capture.graph(n)
                self.assertEqual(graph["format"], "scout/1")
                self.assertEqual(graph["mode"], "Terminal")
                self.assertEqual(graph["initial"], [0])
                self.assertEqual(graph["atoms"], {
                    "push": "step", "pop": "step", "tick": "step",
                    "empty": "state", "present": "state", "full": "state",
                })
                self.assertEqual(len(graph["rows"]), n + 1)
                state = graph["initial"][0]
                raw = deque(maxlen=n)
                for command in ("push", "pop"):
                    for _ in range(n + 1):
                        for name in ("tick", command):
                            self.assertEqual(state, len(raw))
                            row = graph["rows"][state]
                            facts = ["present"] if raw else ["empty"]
                            if len(raw) == raw.maxlen:
                                facts.append("full")
                            self.assertEqual(row["truth"], facts)
                            actions = row["actions"]
                            self.assertEqual([a["name"] for a in actions],
                                             ["push", "pop", "tick"])
                            edge = next(a for a in actions if a["name"] == name)
                            self.assertEqual(edge["truth"], [name])
                            if name == "push":
                                raw.append("x")
                            elif name == "pop" and raw:
                                raw.popleft()
                            state = edge["to"]
                            self.assertEqual(state, len(raw))

    def test_replay_from_empty_for_each_command(self):
        # Length alone cannot distinguish popleft from pop, or an attempted
        # operation at a boundary from a skipped one. Record the actual calls.
        recordings = []

        class RecordedDeque(deque):
            def __init__(self, *, maxlen):
                super().__init__(maxlen=maxlen)
                self.calls = []
                recordings.append((maxlen, self.calls))

            def append(self, value):
                self.calls.append(("append", value))
                super().append(value)

            def popleft(self):
                self.calls.append(("popleft",))
                return super().popleft()

        with patch.object(capture, "deque", RecordedDeque):
            capture.graph(2)
        push = ("append", "x")
        expected = []
        for length in range(3):
            prefix = [push] * length
            expected.extend([(2, prefix + [push]), (2, prefix + [("popleft",)]),
                             (2, prefix)])
        self.assertEqual(recordings, expected)

    def test_invalid_capacity(self):
        for n in (0, -1, 49, True, 1.5):
            with self.subTest(capacity=n), self.assertRaises(ValueError):
                capture.graph(n)


if __name__ == "__main__":
    unittest.main()
