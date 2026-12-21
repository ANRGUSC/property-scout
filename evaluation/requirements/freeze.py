"""Create the separately frozen benign scheduler cohort; no agent calls."""
import json
from pathlib import Path
from scout.adapters import fingerprint, graph

HERE = Path(__file__).resolve().parent


def scheduler(kind):
    # Phase 0 has never accepted; phase 1 has one outstanding job; phase 2
    # completed the job. Work is offered only once. The selected scenario
    # controls whether the job can be accepted and whether work is deferred.
    def actions(phase):
        if phase == 0:
            yield ("idle", 0) if kind == "no-admission" else ("admit", 1)
        elif phase == 1:
            if kind != "defer":
                yield "run", 2
            else:
                yield "wait", 1
        else:
            yield "idle", 2
    return graph([0], actions, {"finished": lambda s: s == 2},
                 {"admit": lambda _, a, __: a == "admit"})


def main():
    models = []
    for m in ("normal", "defer", "no-admission"):
        packet = scheduler(m)
        (HERE / f"{m}.json").write_text(json.dumps(packet, sort_keys=True, indent=2) + "\n")
        models.append(dict(id=m, path=m + ".json", sha256=fingerprint(packet),
                           bounds="one offered job, one worker; all encoded schedules",
                           revision="cohort/1:" + m))
    manifest = dict(
        schema="scout-campaign/1", component="single-job admission and scheduling",
        models=models, requirements=[
            dict(id="completion", reference="PROTOCOL.md#admission-contract",
                 statement="Once admitted, the job eventually finishes.", trigger="admit",
                 formula=["always", ["implies", "admit", ["eventually", "finished"]]]),
        ])
    (HERE / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
