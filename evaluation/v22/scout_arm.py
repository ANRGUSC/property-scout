"""Invoke the same project API as run --checks and review retained results."""

from collections import Counter

from .fixtures import MODELS, PRODUCT_LIMIT, SECONDS, load
from scout import project
from scout.gates import HUMAN
from scout.witness import explain


def run(output, fixture_root):
    path = output / "project.db"
    with project.connect(path, create=True) as db:
        project.register(db, fixture_root / "manifest.json", list(MODELS))

    for name in MODELS:
        with project.connect(path) as db:
            project.run(db, [name], reviews=[], backend="portable", seconds=SECONDS,
                        product_limit=PRODUCT_LIMIT, checks=load(fixture_root / (name + "-checks.json")))


def decision(result, packet):
    first, second = result["first"], result["repeat"]
    raw = first["result"]
    verdict = raw["verdict"]
    consistent = (first["state_count"] == second["state_count"]
                  and first["hits"] == second["hits"] and verdict == second["result"]["verdict"])
    states = first["state_count"]
    # The fixture's two declared state predicates are complements. The opt-in
    # check records coverage of its goal, so the complement measures exposure.
    hits = states - first["hits"]["settled"]
    reasons = result["reasons"]
    tool_status = result["status"]
    complete = consistent and (
        verdict == "Verified" and tool_status == "observed-pass" and not reasons
        or verdict == "Verified" and tool_status == "incomplete" and hits == 0
        and reasons == ["constant-observable"]
        or verdict == "Violated" and tool_status == "violation-observed" and not reasons
    )
    status, witness, replayed = "incomplete", None, 0
    if complete and verdict == "Violated":
        traces = [explain(packet, ("settled", ()), entry["result"], kind="recover")
                  for entry in (first, second)]
        witness = [hop["action"] for hop in traces[0]["prefix"]]
        replayed = len(traces)
        status = "failure"
    elif complete:
        status = "pass" if hits else "unexercised"
    row = dict(model=result["model"], claim=result["id"], status=status, complete=complete,
               state_count=states, trigger_hits=hits, source_sha256=result["graph_sha256"],
               evidence_sha256=result["evidence_sha256"], witness=witness,
               tool_status=tool_status, tool_reasons=reasons, engine_verdict=verdict,
               tool_review_required=result["review_required"])
    return row, replayed


def review(output, fixture_root):
    decisions, replays, checkpoints = [], 0, 0
    human_open, automated_open, engines = Counter(), Counter(), []
    with project.connect(output / "project.db") as db:
        run_ids = [record["run_id"] for record in project.history(db)]
        for run_id in run_ids:
            record = project.get_run(db, run_id)
            checkpoints += 1
            for result in record["checks"]["results"]:
                name = result["model"]
                row, replayed = decision(result, load(fixture_root / (name + ".json")))
                decisions.append(row)
                replays += replayed
                if result["tools"] not in engines:
                    engines.append(result["tools"])
            for gate_row in record["gates"]:
                for gate, result in gate_row["gates"].items():
                    if result["status"] != "pass":
                        counter = human_open if gate in HUMAN else automated_open
                        counter[gate] += 1
    return dict(decisions=decisions, model_checkpoints=checkpoints,
                programmed_model_rereads=checkpoints, control_witness_replays=replays,
                tool_human_gates_open=dict(human_open), tool_other_gates_open=dict(automated_open),
                tool_supplemental_reviews_open=sum(r["tool_review_required"] for r in decisions),
                tool_identities=engines)
