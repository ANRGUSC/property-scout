import subprocess, tempfile
from pathlib import Path
from scout.engine import check_graph

ROOT = Path(__file__).resolve().parent
KERNEL = "sdde/model-check/src/kernel.rs"
PROTOCOL = "espnow-protocols-rust/protocols/two-phase-commit/src/transition.rs"
# Each transformation is performed on a fresh temporary copy of the indicated kernel.
MUTATIONS = {
    "payout": (KERNEL, "s.seller_paid = 5 + 2", "s.seller_paid = 5 + 1"),
    "no_refund": (KERNEL, "deadline && s.time == 2", "deadline && s.time == 3"),
    "early_close": (KERNEL, "open && s.buyer && s.seller", "open && s.buyer"),
    "any_yes": (PROTOCOL, "p && q && r", "p || q || r"),
    "omit_r": (
        PROTOCOL,
        "(state.p, state.q, state.r)",
        "(state.p, state.q, Some(true))",
    ),
    "no_abort_report": (
        PROTOCOL,
        "state.started && (!commit || willing)",
        "state.started && commit && willing",
    ),
}


def rust_graph(repos, scenario, mutation=None):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        src = (ROOT / "export.rs").read_text()
        for tag, rel in [("KERNEL_PATH", KERNEL), ("PROTOCOL_PATH", PROTOCOL)]:
            path = (Path(repos) / rel).resolve()
            if mutation and MUTATIONS[mutation][0] == rel:
                _, old, new = MUTATIONS[mutation]
                code = path.read_text()
                if code.count(old) != 1:
                    raise RuntimeError("mutation no longer applies")
                path = d / path.name
                path.write_text(code.replace(old, new))
            src = src.replace(tag, str(path))
        (d / "main.rs").write_text(src)
        subprocess.run(
            ["rustc", "--edition", "2021", str(d / "main.rs"), "-o", str(d / "export")],
            check=True,
        )
        lines = subprocess.check_output(
            [str(d / "export"), scenario], text=True
        ).splitlines()
    if scenario in ("base", "deadline"):
        roles = dict(
            buyer="evidence",
            seller="evidence",
            pending="start",
            fundedExpired="start",
            settled="outcome",
            refunded="outcome",
            closed="outcome",
            fundsHeld="state",
            receivedPrice="effect",
            change="effect",
            balanced="contract",
        )
        steps = {"approve": "BuyerApproves", "refund": "Refund", "tick": "Tick"}
        roles.update(approve="event", refund="event", tick="event")
        fair = ["refund"] if scenario == "deadline" else ["approve"]
        windows = [["pending", "closed"]]
        notes = [
            "sdde/model-check/src/kernel.rs · step. Model amounts 5 and 2, time 0..2, idle allowed.",
            "Single escrow. The deadline extension is a separate design. No SDK, authorization or token execution.",
        ]
    else:
        roles = dict(
            started="start",
            allVoted="evidence",
            allYes="evidence",
            noVote="evidence",
            commit="peer",
            abort="peer",
            decided="outcome",
            allReported="outcome",
            participantCommit="peer",
            participantAbort="peer",
        )
        steps = {"deliverVote": "vote ", "deliverDecision": "decision "}
        roles.update(deliverVote="event", deliverDecision="event")
        fair = []
        windows = [["started", "decided"]]
        notes = [
            PROTOCOL
            + " · on_timer, on_frame, finish. One C and three participants P/Q/R. All eight willingness choices.",
            "One copy per send. Arbitrary order. The loss variant may discard each final decision. No retransmission, duplicate or crash.",
        ]
    rows = []
    for line in lines:
        what, k, v = line.split("\t")
        if what == "S":
            if int(k) != len(rows):
                raise ValueError("sparse exporter")
            rows.append(dict(truth=v.split(",") if v else [], actions=[]))
        else:
            rows[-1]["actions"].append(
                dict(
                    name=k,
                    to=int(v),
                    truth=[a for a, p in steps.items() if k.startswith(p)],
                )
            )
    g = check_graph(
        dict(
            format="scout/1",
            initial=[0],
            mode="Terminal",
            rows=rows,
            atoms={k: "step" if k in steps else "state" for k in roles},
        )
    )
    return g, dict(roles=roles, fair=fair, windows=windows, sources=notes)
