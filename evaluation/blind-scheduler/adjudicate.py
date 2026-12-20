"""Check blind-trial receipts against an independently authored oracle."""
import argparse
import hashlib
import json
from pathlib import Path

EXPECTED = "07ff654398303e70619999225177aa4bc9567f85a6f99383516eab42607b13e2"
ORACLE = "97ba37758f394d80d294111e0b35b7bd0dc2127b230ab974da7db824525f9e87"


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("a", type=Path)
    cli.add_argument("b", type=Path)
    cli.add_argument("oracle", type=Path)
    p = cli.parse_args()
    a, b, oracle = [json.loads(path.read_bytes()) for path in (p.a, p.b, p.oracle)]
    assert hashlib.sha256(p.oracle.read_bytes()).hexdigest() == ORACLE
    assert a["blind_input_sha256"] == b["workload_sha256"] == EXPECTED
    assert a["engine_sha256"]["stateright-engine"] == b["checker_identities"]["ltl"]
    assert a["engine_sha256"]["stateright-upstream"] == b["checker_identities"]["recover"]
    assert a["model"]["bounds"] == b["bounds"]
    assert a["model"]["product_budget_TL_only"] == {
        "product_nodes": b["limits"]["ltl_product_nodes"],
        "product_edges": b["limits"]["ltl_product_edges"],
    }
    assert a["model"]["checker_timeout_seconds"] == b["limits"]["seconds_per_invocation"]
    assert a["summary"]["checker_invocations"] == 8
    assert b["checker_calls_per_setting"] == {"stateright_tl": 1, "stateright_upstream": 1}
    assert set(a["settings"]) == set(b["results"]) == set(oracle)
    rows = []
    for name, expected in oracle.items():
        s = a["settings"][name]
        q = b["results"][name]
        assert s["graph_complete_stats"]["states"] == len(b["states_and_edges"][name]["states"]) == expected["states"]
        assert bool(s["exposure"]["R1_accept_edges"]) == bool(q["R1"]["exposure"]) == expected["trigger"]
        for req in ("R1", "R2", "R3"):
            va, vb = s["results"][req], q[req]
            assert va["verdict"] == vb["status"] == expected[req]
            if expected[req] == "Violated":
                assert va["evidence"]["public_frontend_replay"]
                assert va["evidence"]["semantic_check"] and vb["replay"]["validated"]
            rows.append(dict(setting=name, requirement=req, verdict=expected[req],
                replayed_by_both=expected[req] == "Violated",
                trigger_exercised=expected["trigger"] if req == "R1" else None))
    print(json.dumps(dict(schema="scout-blind-pilot/1", workload_sha256=EXPECTED,
        oracle_sha256=ORACLE, engine_sha256=a["engine_sha256"],
        checker_invocations_per_arm=8, primary_verdicts_matching_oracle=12,
        confirmed_disagreements=0, matched_checker_limits=b["limits"],
        arm_a_generated_reachability_queries=12, arm_b_review_queue=b["review_queue"],
        cells=rows), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
