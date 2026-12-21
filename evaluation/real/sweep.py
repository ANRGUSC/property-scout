"""Exercise an entire real campaign from capture through independent scoring."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scout import batch, project
from . import capture, adjudicate, score


def sweep(data, database):
    evidence = adjudicate.audit(data)
    path = data / "campaign.json"
    manifest = adjudicate.read(path)
    models = [m["id"] for m in manifest["models"]]
    from .worker import orders
    order = [model for group in orders(manifest) for model in group]
    with project.connect(database, create=True) as db:
        project.register(db, path, models)
    partial = batch.start(database, "sweep", models=order, backend="dual", max_models=5)
    final = batch.resume(database, "sweep")
    if partial["status"] != "paused" or final["completed"][:5] != partial["completed"]:
        raise ValueError("invalid handoff")
    report = score.score(database, path)
    if report.pop("models") != order or report["validated"] != evidence["claims"]:
        raise ValueError("incomplete sweep")
    return dict(capture=evidence, verified=report)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        capture.capture(root / "data")
        print(json.dumps(sweep(root / "data", root / "sweep.db"), indent=2))
