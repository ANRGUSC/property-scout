"""Bounded, in-memory HTTP and WebSocket histories."""

from itertools import combinations

import h11
from websockets.exceptions import ConnectionClosedOK, InvalidState
from websockets.frames import OP_CLOSE, OP_PING, OP_TEXT
from websockets.protocol import CLIENT, CLOSED, SERVER, Protocol

from .capture import capture


def _tree(paths, replay):
    # Prefixes only constrain calls. All observations come from fresh instances.
    branches = {}
    depth = 0
    for path in paths:
        depth = max(depth, len(path))
        for i, name in enumerate(path):
            branches.setdefault(path[:i], {})[name] = None
    return capture(lambda path: branches.get(path, ()), depth, replay)


def _http_paths():
    reply = ("respond", "send_body", "finish")
    for request in ("get", "post", "close"):
        reads = ("read", "read") if request == "post" else ("read",)
        for slots in combinations(range(len(reads) + len(reply)), len(reads)):
            writes = iter(reply)
            order = tuple("read" if i in slots else next(writes)
                          for i in range(len(reads) + len(reply)))
            tail = ("reset", "eof") if request == "close" else (
                "reset", "second", "read", *reply, "reset", "eof")
            yield (request, *order, *tail)
            # Probe each incomplete phase once in a separate history.
            for i in range(len(order)):
                yield (request, *order[:i], "reset", *order[i:], *tail)
            if request == "post":
                yield (request, "continue", *order, *tail)


_PHASES = {h11.IDLE: "idle", h11.SEND_RESPONSE: "response",
           h11.SEND_BODY: "body", h11.DONE: "done",
           h11.MUST_CLOSE: "must_close", h11.CLOSED: "closed"}
_GET = b"GET / HTTP/1.1\r\nHost: example.org\r\n"
_SECOND = _GET + b"\r\n"
_REQUESTS = {
    "get": _SECOND,
    "close": _GET + b"Connection: close\r\n\r\n",
    "post": (b"POST / HTTP/1.1\r\nHost: example.org\r\n"
             b"Content-Length: 1\r\nExpect: 100-continue\r\n\r\nx"),
}


def _http_replay(path, pipeline):
    conn = h11.Connection(h11.SERVER)

    def facts():
        result = ["server_" + _PHASES[conn.our_state], "peer_" + _PHASES[conn.their_state]]
        if conn.trailing_data[0]:
            result.append("buffered")
        return result

    writes = {
        "continue": (h11.InformationalResponse(status_code=100, headers=[]), "sent_continue"),
        "respond": (h11.Response(status_code=200, headers=[("Content-Length", "1")]), "sent_response"),
        "send_body": (h11.Data(data=b"y"), "sent_data"),
        "finish": (h11.EndOfMessage(), "sent_end"),
    }
    initial, history = facts(), []
    for op in path:
        if op == "reset":
            try:
                conn.start_next_cycle()
            except h11.LocalProtocolError:
                step = "cycle_rejected"
            else:
                step = "cycle_started"
        elif op in writes:
            event, step = writes[op]
            conn.send(event)
        else:
            if op in _REQUESTS:
                extra = _SECOND if pipeline and op != "close" else b""
                conn.receive_data(_REQUESTS[op] + extra)
            elif op == "second":
                if not pipeline:
                    conn.receive_data(_SECOND)
            elif op == "eof":
                conn.receive_data(b"")
            elif op != "read":
                raise ValueError(op)
            step = {h11.Request: "read_request", h11.Data: "read_data",
                    h11.EndOfMessage: "read_end", h11.ConnectionClosed: "read_eof"}[
                        type(conn.next_event())]
        history.append(([step], facts()))
    return initial, history


def h11_case(variant: bool):
    return _tree(_http_paths(), lambda path: _http_replay(path, variant))


def _ws_paths():
    for traffic in ((), ("text",), ("ping",), ("peer_text",), ("peer_ping",),
                    ("peer_text", "text"), ("ping", "peer_ping")):
        for ending in ((), ("close",), ("peer_close",), ("peer_error",),
                       ("close", "peer_close"), ("close", "peer_error"),
                       ("close", "peer_text", "peer_close"),
                       ("close", "peer_ping", "peer_close")):
            yield (*traffic, *ending, "eof")
            if ending:
                for probe in ("text", "close"):
                    yield (*traffic, *ending, probe, "eof")
            if ending == ("close",):
                yield (*traffic, "close", "ping", "peer_close", "eof")
            for probe in ("text", "close", "ping", "eof"):
                yield (*traffic, *ending, "eof", probe)


def _ws_replay(path, client):
    local = Protocol(CLIENT if client else SERVER)
    peer = Protocol(SERVER if client else CLIENT)

    def facts():
        result = [local.state.name.lower()]
        if local.close_sent is not None:
            result.append("close_sent")
        if local.close_rcvd is not None:
            result.append("close_received")
        if local.close_expected():
            result.append("close_expected")
        if local.close_code == 1000:
            result.append("normal_code")
        if local.close_code == 1006:
            result.append("abnormal_code")
        if local.state is CLOSED and isinstance(local.close_exc, ConnectionClosedOK):
            result.append("clean_close")
        return result

    send = {"text": lambda p: p.send_text(b"ok"), "ping": lambda p: p.send_ping(b"p"),
            "close": lambda p: p.send_close(1000), "error": lambda p: p.send_close(1011)}
    initial, history = facts(), []
    for op in path:
        step = []
        if op == "eof":
            local.receive_eof()
            step.append("eof")
        elif op.startswith("peer_"):
            send[op[5:]](peer)
            for chunk in peer.data_to_send():
                local.receive_data(chunk)
            for frame in local.events_received():
                step.append({OP_TEXT: "received_text", OP_PING: "received_ping",
                             OP_CLOSE: "received_close"}[frame.opcode])
        else:
            try:
                send[op](local)
            except InvalidState:
                step.append("write_rejected")
            else:
                step.append("sent_" + op)
        for chunk in local.data_to_send():
            step.append("emitted_frame" if chunk else "emitted_eof")
        history.append((step, facts()))
    return initial, history


def websocket_case(variant: bool):
    return _tree(_ws_paths(), lambda path: _ws_replay(path, variant))
