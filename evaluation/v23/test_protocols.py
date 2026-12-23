import unittest

import h11
from websockets.exceptions import ConnectionClosedOK, InvalidState
from websockets.frames import Frame, OP_CLOSE
from websockets.protocol import CLIENT, CLOSED, SERVER, Protocol

from .protocols import h11_case, websocket_case


def walk(graph, *names):
    row = graph["rows"][0]
    for name in names:
        edge, = [a for a in row["actions"] if a["name"] == name]
        row = graph["rows"][edge["to"]]
        yield set(edge["truth"]), set(row["truth"])


class ProtocolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = [h11_case(v) for v in (False, True)]
        cls.ws = [websocket_case(v) for v in (False, True)]

    def test_transfer(self):
        for a, b in (self.http, self.ws):
            self.assertEqual(a["atoms"], b["atoms"])
            self.assertNotEqual(a["rows"], b["rows"])
            for graph in (a, b):
                for row in graph["rows"]:
                    if not row["actions"]:
                        terminal = "peer_closed" if "peer_closed" in graph["atoms"] else "closed"
                        self.assertIn(terminal, row["truth"])

    def test_reset_while_request_unfinished(self):
        for pipeline, graph in enumerate(self.http):
            # Generate requests with a client instead of the adapter's byte literals.
            def request():
                client = h11.Connection(h11.CLIENT)
                return (client.send(h11.Request(method="GET", target="/",
                                                headers=[("Host", "localhost")]))
                        + client.send(h11.EndOfMessage()))

            server = h11.Connection(h11.SERVER)
            server.receive_data(request() * (1 + pipeline))
            self.assertIsInstance(server.next_event(), h11.Request)
            server.send(h11.Response(status_code=200, headers=[("Content-Length", "1")]))
            server.send(h11.Data(data=b"x"))
            server.send(h11.EndOfMessage())
            with self.assertRaises(h11.LocalProtocolError):
                server.start_next_cycle()
            trace = list(walk(graph, "get", "respond", "send_body", "finish",
                              "reset", "read", "reset", "second"))
            self.assertEqual(trace[4], ({"cycle_rejected"}, trace[3][1]))
            self.assertIsInstance(server.next_event(), h11.EndOfMessage)
            server.start_next_cycle()
            self.assertEqual(trace[6][0], {"cycle_started"})
            self.assertEqual("buffered" in trace[6][1], bool(server.trailing_data[0]))
            if not pipeline:
                server.receive_data(request())
            self.assertIsInstance(server.next_event(), h11.Request)
            self.assertEqual(trace[7][0], {"read_request"})

    def test_close_header_and_continue(self):
        for graph in self.http:
            trace = list(walk(graph, "close", "read", "respond", "send_body",
                              "finish", "reset", "eof"))
            self.assertEqual(trace[-2], ({"cycle_rejected"}, {"peer_must_close", "server_must_close"}))
            post = list(walk(graph, "post", "continue", "read"))
            self.assertEqual(post[1][0], {"sent_continue"})
            self.assertEqual(post[2][0], {"read_data"})

    def test_peer_close(self):
        for side, graph in zip((SERVER, CLIENT), self.ws):
            p = Protocol(side)
            p.receive_data(Frame(OP_CLOSE, b"\x03\xe8").serialize(mask=side is SERVER))
            self.assertEqual(p.events_received()[0].opcode, OP_CLOSE)
            output = p.data_to_send()
            close, probe, eof = walk(graph, "peer_close", "text", "eof")
            self.assertEqual("emitted_eof" in close[0], b"" in output)
            self.assertIn("emitted_frame", close[0])
            self.assertIsNone(p.close_code)
            self.assertNotIn("normal_code", close[1])
            with self.assertRaises(InvalidState):
                p.send_text(b"hi")
            self.assertEqual(probe, ({"write_rejected"}, close[1]))
            p.receive_eof()
            self.assertIs(p.state, CLOSED)
            self.assertIsInstance(p.close_exc, ConnectionClosedOK)
            self.assertTrue({"clean_close", "normal_code", "closed"} <= eof[1])

    def test_interrupted_and_error_closures(self):
        for graph in self.ws:
            interrupted = list(walk(graph, "close", "eof", "eof"))
            self.assertIn("abnormal_code", interrupted[1][1])
            self.assertEqual(interrupted[2], ({"eof"}, interrupted[1][1]))
            error = list(walk(graph, "close", "peer_error", "eof"))
            self.assertIn("close_received", error[-1][1])
            self.assertNotIn("clean_close", error[-1][1])
