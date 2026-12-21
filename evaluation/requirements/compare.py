"""Run the two deterministic matched workflows on the frozen cohort."""
import json
import os
import sys
from pathlib import Path
from scout.campaign import execute
from scout.adapters import fingerprint

HERE = Path(__file__).resolve().parent
LIMIT = 100000
SECONDS = 90
EXPECTED = {"normal": ("Verified", True), "defer": ("Violated", True),
            "no-admission": ("Verified", False)}


def direct(packet):
    # Use the public Frontends API, not Scout's wire client, fixture generator,
    # report logic or truth evaluator. The two arms share the checker by design.
    import stateright as sr
    rows = packet["rows"]

    def edges(state):
        return [(a["name"], a["to"]) for a in rows[state]["actions"]]

    model = sr.Model(packet["initial"], edges)
    done = sr.atom("finished", lambda s: "finished" in rows[s]["truth"])
    admit = sr.step("admit", lambda s, a, t: any(
        q["name"] == a and q["to"] == t and "admit" in q["truth"]
        for q in rows[s]["actions"]))
    report = model.check(
        sr.ltl("completion", admit.implies(done.eventually()).always()),
        mode=packet["mode"], limits=dict(product_nodes=LIMIT, product_edges=LIMIT * 5),
        engine=os.environ.get("SCOUT_ENGINE"), timeout=SECONDS,
    )
    result, = report.results
    if result.trace is not None:
        model.replay(result.trace, mode=packet["mode"])
    return result.verdict, result.trace is not None


def main():
    manifest = HERE / "manifest.json"
    definitions = json.loads(manifest.read_bytes())
    identifiers = list(EXPECTED)
    campaign = execute(manifest, identifiers, seconds=SECONDS, product_limit=LIMIT)
    sys.path.insert(0, str(Path(os.environ["SR_HOME"]) / "python"))
    outputs = []
    for cell in campaign["cells"]:
        name = cell["model"]
        spec = next(x for x in definitions["models"] if x["id"] == name)
        graph = json.loads((HERE / spec["path"]).read_bytes())
        if fingerprint(graph) != spec["sha256"]:
            raise RuntimeError("direct-arm input no longer matches the frozen hash")
        wanted, reached = EXPECTED[name]
        verdict, replayed = direct(graph)
        exposure = cell["exposure"] > 0
        assert wanted == verdict == cell["status"], (wanted, verdict, cell["status"])
        assert reached == exposure
        assert replayed == ("trace" in cell["result"]) == (wanted == "Violated")
        outputs.append(dict(model=name, direct=verdict, scout=cell["status"],
                            both_replayed_witness=replayed, trigger_reached=exposure))
    print(json.dumps(dict(scope="deterministic matched fixture; no live agent",
                          engine_sha256=campaign["engine_sha256"],
                          manifest_sha256=campaign["manifest_sha256"],
                          limits=campaign["limits"], results=outputs,
                          scout_review=campaign["review_queue"]), indent=2))


if __name__ == "__main__":
    main()
