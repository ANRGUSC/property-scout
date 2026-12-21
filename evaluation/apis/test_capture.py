"""Small adapter checks using only the public command contract."""

import unittest

if __package__:
    from .capture import capture, observe
else:
    from capture import capture, observe


class CaptureTests(unittest.TestCase):
    def test_sqlite_transaction_boundaries(self):
        history = ["put1", "begin", "put0"]
        self.assertEqual(observe("sqlite2", history), [[0, True, 1], "ok"])
        self.assertEqual(observe("sqlite2", history + ["begin"]), [[0, True, 1], "invalid"])
        self.assertEqual(observe("sqlite2", history + ["rollback"]), [[1, False, 1], "ok"])
        self.assertEqual(observe("sqlite2", history + ["commit"]), [[0, False, 0], "ok"])
        self.assertEqual(observe("sqlite2", ["commit"]), [[2, False, 2], "invalid"])
        self.assertEqual(observe("sqlite2", []), [[2, False, 2], "reset"])

    def test_stream_cursor_and_contents(self):
        history = ["read", "cut", "write"]
        self.assertEqual(observe("stream2", ["read"]), [["AB", 1], "A"])
        self.assertEqual(observe("stream2", history[:2]), [["A", 1], "ok"])
        self.assertEqual(observe("stream2", history + ["write"]), [["AB", 2], "full"])
        self.assertEqual(observe("stream2", history + ["read"]), [["AB", 2], "eof"])
        self.assertEqual(observe("stream2", history + ["rewind", "write"]), [["BB", 1], "ok"])
        self.assertEqual(observe("stream0", []), [["", 0], "reset"])

    def test_permits_probe_restores(self):
        self.assertEqual(observe("permits2", ["release"]), [[2], "full"])
        self.assertEqual(observe("permits2", ["acquire", "probe"]), [[1], "ok"])
        history = ["acquire", "probe", "acquire"]
        self.assertEqual(observe("permits2", history + ["probe"]), [[0], "empty"])
        self.assertEqual(observe("permits2", history + ["acquire"]), [[0], "empty"])
        self.assertEqual(observe("permits2", history + ["release"]), [[1], "ok"])
        self.assertEqual(observe("permits2", []), [[2], "reset"])

    def test_bfs_and_command_order(self):
        graph = capture("permits3")
        self.assertEqual(graph["initial"], [3])
        self.assertEqual(graph["commands"], ["acquire", "release", "probe"])
        self.assertEqual(
            [(state, command) for state, command, _, _ in graph["edges"]],
            [([n], cmd) for n in (3, 2, 1, 0) for cmd in graph["commands"]],
        )

    def test_reject_out_of_domain_commands(self):
        with self.assertRaises(ValueError):
            observe("sqlite0", ["SELECT 1"])


if __name__ == "__main__":
    unittest.main()
