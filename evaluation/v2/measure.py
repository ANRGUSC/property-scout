"""Run the same finite graphs, formula batches and per-checker limits in each arm."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from scout import audit, campaign, compare, engine, witness
from scout.adapters import fingerprint

from . import fixtures, suite


SECONDS = 30
PRODUCT_LIMIT = 100_000
BACKENDS = {"ltl": "stateright-tl", "recover": "stateright"}


def _formula(value):
    return tuple(map(_formula, value)) if isinstance(value, list) else value


def direct(manifest, models):
    """Use the native Frontends client without a campaign planner or oracle."""
    rows = []
    for label, graph in models.items():
        for kind, backend in BACKENDS.items():
            jobs = {r["id"]: (_formula(r["formula"]), ())
                    for r in manifest["requirements"] if r.get("kind", "ltl") == kind}
            results = engine.run(graph, jobs.values(), kind=kind, backend=backend,
                                 seconds=SECONDS, limit=PRODUCT_LIMIT)
            for claim, job in jobs.items():
                result = results[job]
                if result["verdict"] == "Violated":
                    witness.explain(graph, job, result, kind=kind)
                rows.append(dict(model=label, requirement=claim, backend=backend,
                                 status=result["verdict"], result=result))
    return rows


def _equivalence(machine, models):
    roles = {role: models[model] for model, role in fixtures.assignments(machine).items()}
    left, right = roles["reference"], roles["equivalent"]
    if len(left["rows"]) >= len(right["rows"]) or not compare.compare(left, right)["equivalent"]:
        raise ValueError(f"{machine.name}: expected distinct bisimilar controls")


def _campaign(path, labels, dual):
    ledger = campaign.execute(path, labels, product_limit=PRODUCT_LIMIT, seconds=SECONDS,
                              backend="native" if dual else "portable", cross_check=dual)
    report = audit.audit(path, ledger, labels)
    if dual and report["cross_check_violations_replayed"] != report["violations_replayed"]:
        raise ValueError("mismatched replay counts")
    return ledger


def _record(rows, machine, arm, cells, expected):
    wanted = {(label, key) for label, claims in expected.items() for key in claims}
    for cell in cells:
        label, key, status = cell["model"], cell["requirement"], cell["status"]
        if (label, key) not in wanted:
            raise ValueError(f"{machine.name}/{arm}: unexpected or duplicate decision")
        wanted.remove((label, key))
        row = dict(machine=machine.name, model=label, requirement=key,
                   status=status, expected=expected[label][key])
        if arm == "dual":
            row["secondary"] = cell["cross_check"]["status"]
        rows.append(row)
    if wanted:
        raise ValueError(f"{machine.name}/{arm}: missing decisions")


def _score(rows):
    counts = Counter(row["status"] for row in rows)
    mismatches = [row for row in rows if row["status"] != row["expected"]
                  or row.get("secondary", row["status"]) != row["expected"]]
    return dict(decisions=len(rows), verdicts=dict(counts), mismatches=mismatches,
                violations_replayed=counts["Violated"],
                secondary_violations_replayed=sum(row.get("secondary") == "Violated" for row in rows),
                decisions_sha256=fingerprint(rows))


def identities(native):
    engines = {"portable": campaign.portable_identity()}
    if native:
        engines.update({backend: campaign.engine_identity(kind) for kind, backend in BACKENDS.items()})
    return engines


def measure(split="all", native=False, evidence=None):
    frozen = suite.verify()
    machines = fixtures.machine_set(split)
    engines = identities(native)
    arms = ("frontends", "portable", "dual") if native else ("portable",)
    observations = {arm: [] for arm in arms}
    with TemporaryDirectory() as scratch:
        root = Path(evidence) if evidence else Path(scratch) / "exercises"
        fixtures.export(root, split)
        for machine in machines:
            folder = root / machine.name
            manifest, models = fixtures.task(machine)
            _equivalence(machine, models)
            expected = frozen[machine.name]["expected"]
            for arm in arms:
                if arm == "frontends":
                    cells = direct(manifest, models)
                    artifact = dict(manifest_sha256=fingerprint(manifest), cells=cells)
                else:
                    artifact = _campaign(folder / "campaign.json", list(models), arm == "dual")
                    cells = artifact["cells"]
                if artifact["manifest_sha256"] != frozen[machine.name]["manifest_sha256"]:
                    raise ValueError(f"{machine.name}: manifest drift")
                if evidence:
                    fixtures.save(folder / (arm + ".json"), artifact)
                _record(observations[arm], machine, arm, cells, expected)
    if engines != identities(native):
        raise ValueError("checker changed during measurement")
    scores = {arm: _score(rows) for arm, rows in observations.items()}
    return dict(schema="scout-finite-benchmark/1", freeze_sha256=suite.FROZEN_SHA256,
                split=split, machines=len(machines), families=dict(Counter(m.family for m in machines)),
                scenarios=sum(len(frozen[m.name]["expected"]) for m in machines),
                equivalent_pairs_checked=len(machines), engines=engines,
                limits=dict(seconds_per_model_kind_checker=SECONDS, product_nodes=PRODUCT_LIMIT),
                arms=scores, passed=all(not s["mismatches"] for s in scores.values()))
