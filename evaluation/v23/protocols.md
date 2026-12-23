# Local protocol captures

Both adapters replay paths from scratch, retaining every prefix and branching
only over the listed scenarios. The graph records local observations. A leaf
marks the limit of the experiment. No sockets, timers or external servers run.
Both configurations exercise every declared atom. Run the independent checks
with `python -m unittest evaluation.v23.test_protocols` from the repository root.

## HTTP/1.1 cycle reuse

h11 0.16.0 runs as a server. Each graph has 1,094 rows and 110 leaves at
depths 7–15. The first call feeds a complete GET, GET with Connection close,
or one-byte POST with Expect 100-continue and consumes one request event.
The driver explores every interleaving of remaining input events with a
200 response, one byte of data and an end event. Separate paths insert one
early reset probe at each incomplete stage or a 100 response for POST.
All paths try resetting at completion. Persistent paths process one more
GET, reset again and read EOF. Close paths proceed directly to EOF after the
reset attempt. The transfer configuration delivers the second request in the
first input buffer. Its second request operation only advances the parser.

Server and peer phases come from our_state and their_state. The body and
response suffixes mean SEND_BODY and SEND_RESPONSE. The buffered flag reads
the byte component of trailing_data. Read labels reflect next_event types,
send labels report successful calls, and cycle_rejected records a
LocalProtocolError from start_next_cycle. A successful send can return
empty bytes. The driver doesn't model arbitrary fragmentation or unlimited
keep-alive.

## WebSocket closure

websockets 16.0 Protocol starts OPEN as SERVER, then CLIENT for transfer.
Each graph has 567 rows and 329 leaves at depths 2–7. Seven traffic prefixes
exercise idle, text and ping traffic in both directions, including two
two-operation prefixes. Endings cover abrupt EOF, local close, peer close
(1000 or 1011), crossed closes and inbound text or ping while awaiting a
peer close. Branches probe writes during closing, ping before a peer reply,
and repeat EOF or probe writes after EOF.

An opposite-role Protocol generates incoming bytes. Local output is drained
after each call and recorded as emitted_frame for nonempty chunks and
emitted_eof for the empty sentinel. Output isn't looped back. The driver
controls peer input and stream EOF independently. Random masks aren't
observations. Received events reflect frame opcodes. Successful local sends
and InvalidState rejections are separate observations. State flags use state,
close_sent, close_rcvd and close_expected(). Code flags test close_code for
1000 and 1006 only. A received 1011 matches neither. The clean_close flag
checks close_exc for ConnectionClosedOK once CLOSED. No opening handshake
or transport shutdown scheduling is modeled.
