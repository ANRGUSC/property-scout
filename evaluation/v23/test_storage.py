import unittest

from .storage import queue_case, sqlite_case, stream_case


def follow(graph, *names):
    row = graph["rows"][0]
    events = []
    for name in names:
        edge, = [a for a in row["actions"] if a["name"] == name]
        events.extend(edge["truth"])
        row = graph["rows"][edge["to"]]
    return events, set(row["truth"])


class StorageTest(unittest.TestCase):
    def cases(self, factory, size):
        graphs = [factory(v) for v in (False, True)]
        self.assertEqual(graphs[0]["atoms"], graphs[1]["atoms"])
        for graph in graphs:
            self.assertEqual(len(graph["rows"]), size)
            seen = set()
            for row in graph["rows"]:
                seen.update(row["truth"])
                for edge in row["actions"]:
                    self.assertEqual(len(edge["truth"]), 1)
                    seen.update(edge["truth"])
            self.assertEqual(seen, set(graph["atoms"]))
        return graphs

    def test_nested(self):
        default, wrapped = self.cases(sqlite_case, 2801)
        for graph in default, wrapped:
            self.assertEqual(follow(graph, "insert", "rollback_inner", "rollback_inner"),
                             (["insert_ok", "rollback_inner_ok", "rollback_inner_ok"],
                              {"in_transaction", "has_one"}))
            self.assertEqual(follow(graph, "rollback_outer", "release_inner"),
                             (["rollback_outer_ok", "release_inner_missing"], {"in_transaction"}))
        path = ("release_outer", "rollback")
        self.assertEqual(follow(default, *path)[1], {"has_one", "has_two"})
        self.assertEqual(follow(wrapped, *path)[1], set())

    def test_completion(self):
        small, large = self.cases(queue_case, 3280)
        for graph in small, large:
            self.assertEqual(follow(graph, "put", "get")[1], {"empty"})
            self.assertEqual(follow(graph, "put", "get", "done", "done"),
                             (["put_ok", "get_ok", "done_ok", "done_excess"], {"empty", "joined"}))
            self.assertIn("joined", follow(graph, "put", "done")[1])
        path = ("put", "put", "done")
        self.assertEqual(follow(small, *path), (["put_ok", "put_full", "done_ok"], {"full", "joined"}))
        self.assertEqual(follow(large, *path), (["put_ok", "put_ok", "done_ok"], {"full"}))

    def test_clones(self):
        small, large = self.cases(stream_case, 3351)
        for graph in small, large:
            self.assertEqual(follow(graph, "send", "close_sender", "close_sender_clone",
                                    "receive", "receive"),
                             (["sent", "close_sender", "close_sender_clone", "received",
                               "receive_end"], {"no_senders", "two_receivers"}))
            self.assertEqual(follow(graph, "close_receiver", "send", "close_receiver_clone",
                                    "send")[0][-3:], ["sent", "close_receiver_clone", "send_broken"])
        self.assertEqual(follow(small, "send", "send")[0][-1], "send_blocked")
        self.assertEqual(follow(large, "send", "send")[0][-1], "sent")
