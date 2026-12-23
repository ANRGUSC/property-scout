"""Versioned campaign snapshots and atomic runs in a local SQLite file."""

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from . import campaign
from .adapters import fingerprint
from .audit import audit


_SCHEMA = """
CREATE TABLE evidence(digest TEXT PRIMARY KEY, packet TEXT NOT NULL);
CREATE TABLE versions(id INTEGER PRIMARY KEY, digest TEXT NOT NULL, manifest TEXT NOT NULL);
CREATE TABLE runs(id INTEGER PRIMARY KEY, version INTEGER NOT NULL REFERENCES versions(id),
                  created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  digest TEXT NOT NULL, payload TEXT NOT NULL);
PRAGMA user_version = 1;
"""


def _encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _record(value):
    """Fingerprint the exact canonical JSON being saved, serializing only once."""
    data = _encode(value)
    return hashlib.sha256(data.encode("utf-8")).hexdigest(), data


def _decode(digest, data):
    value = json.loads(data, object_pairs_hook=campaign.without_duplicates)
    if fingerprint(value) != digest:
        raise ValueError("stored campaign evidence digest mismatch")
    return value


@contextmanager
def connect(path, *, create=False):
    path = Path(path).resolve()
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=False)
    db = None
    try:
        db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)
        db.execute("PRAGMA foreign_keys=ON")
        if create:
            db.executescript(_SCHEMA)
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("expected a Property Scout v1 database")
        with db:
            yield db
    except BaseException:
        if db:
            db.close()
        if create:
            path.unlink(missing_ok=True)
        raise
    finally:
        if db:
            db.close()


def _version_row(db, number=None):
    if number is None:
        row = db.execute("SELECT id,digest,manifest FROM versions ORDER BY id DESC LIMIT 1").fetchone()
    else:
        row = db.execute("SELECT id,digest,manifest FROM versions WHERE id=?", (number,)).fetchone()
    if row is None:
        raise ValueError("no such campaign version")
    return row


def version(db, number=None):
    row = _version_row(db, number)
    return row[0], _decode(*row[1:])


def register(db, path, approved):
    """Freeze a complete revision. Reapproval is explicit even for unchanged models."""
    path = Path(path).resolve()
    manifest, _ = campaign.plan(path, approved)
    if len(approved) != len(manifest["models"]):
        raise ValueError("approve every model in the snapshot with --model")
    digest, data = _record(manifest)
    # Serialize the comparison and append so concurrent imports cannot both
    # pass the same "is this a new revision?" check.
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT 1 FROM versions LIMIT 1").fetchone():
        _, prior_digest, prior_data = _version_row(db)
        previous = _decode(prior_digest, prior_data)
        if manifest["component"] != previous["component"]:
            raise ValueError("use a new project for a different component")
        if digest == prior_digest:
            raise ValueError("the current snapshot already matches the manifest")
    for spec in manifest["models"]:
        packet = campaign.read_local(path.parent, spec["path"])
        packet_digest, encoded = _record(packet)
        if packet_digest != spec["sha256"]:
            raise ValueError("evidence changed during import")
        db.execute("INSERT OR IGNORE INTO evidence VALUES(?,?)",
                   (packet_digest, encoded))
    number = db.execute("INSERT INTO versions(digest,manifest) VALUES(?,?)",
                        (digest, data)).lastrowid
    return dict(version=number, manifest_sha256=digest, component=manifest["component"],
                models=[s["id"] for s in manifest["models"]],
                requirements=[r["id"] for r in manifest["requirements"]])


class _Snapshot:
    """Index one verified version row. Never retain graph data or results."""

    def __init__(self, row):
        self.row = row
        self.revision, self.digest, data = row
        self.manifest = _decode(self.digest, data)
        self.encoded = _encode(self.manifest).encode("utf-8")
        self.models, self.requirements = campaign._index_manifest(self.manifest)
        # Preserve the manifest order and produce fresh nested lists per audit.
        self.requirements_json = json.dumps(self.requirements, allow_nan=False)
        paths = {}
        self.files = {}
        for key, spec in self.models.items():
            name = Path(campaign.string(spec["path"]))
            if name.is_absolute() or ".." in name.parts or not name.parts or "\0" in spec["path"]:
                raise ValueError("invalid model path")
            campaign.validate_digest(spec["sha256"])
            if paths.setdefault(name, spec["sha256"]) != spec["sha256"]:
                raise ValueError("conflicting model paths")
            self.files[key] = (name, spec["sha256"])
        if any(parent in paths for name in paths for parent in name.parents):
            raise ValueError("conflicting model paths")


@contextmanager
def mounted(db, number=None, *, selected=None):
    """Keep the full manifest for audit, optionally unpacking only selected packets."""
    snapshot = _Snapshot(_version_row(db, number))
    with _mount(db, snapshot, selected) as path:
        yield snapshot.revision, path, snapshot.manifest


@contextmanager
def _mount(db, snapshot, selected):
    keys = snapshot.files if selected is None else selected
    files = dict(snapshot.files[k] for k in keys if k in snapshot.files)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, digest in files.items():
            dest = root / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            packet = db.execute("SELECT packet FROM evidence WHERE digest=?",
                                (digest,)).fetchone()
            if not packet:
                raise ValueError("missing evidence")
            _decode(digest, packet[0])
            dest.write_text(packet[0], encoding="utf-8")
        path = root / ".scout-manifest.json"
        while path.exists():
            path = path.with_name("_" + path.name)
        path.write_bytes(snapshot.encoded)
        yield path


def history(db):
    for run_id, revision, created, digest, payload in db.execute(
            "SELECT id,version,created,digest,payload FROM runs ORDER BY id"):
        yield dict(_run_payload(db, revision, digest, payload),
                   run_id=run_id, version=revision, created=created)


def get_run(db, run_id=None):
    if run_id is None:
        row = db.execute("SELECT max(id) FROM runs").fetchone()
        run_id = row[0]
    row = db.execute("SELECT version,created,digest,payload FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise ValueError("no such run")
    return dict(_run_payload(db, row[0], *row[2:]), version=row[0], created=row[1], run_id=run_id)


def _run_payload(db, revision, digest, payload):
    data = _decode(digest, payload)
    if "checks" in data:
        from . import project_checks

        snapshot = _Snapshot(_version_row(db, revision))
        graphs = {}
        for model in dict.fromkeys(row["model"] for row in data["checks"]["results"]):
            _, model_digest = snapshot.files[model]
            row = db.execute("SELECT packet FROM evidence WHERE digest=?", (model_digest,)).fetchone()
            if row is None:
                raise ValueError("missing supplemental model evidence")
            packet = _decode(model_digest, row[0])
            # Recorded packets were normalized and audited at run time. Preserve
            # offline export when the pinned Frontends checkout is unavailable.
            if packet["format"] == "scout/1":
                graphs[model] = campaign.validate_graph_packet(packet)
        project_checks.validate(data["checks"], data["ledger"], snapshot, graphs)
    return data


def _observations(ledger):
    """Compare outcomes, not which admissible witness each engine returned."""
    return (ledger["backend"], ledger["engines"], ledger["manifest_sha256"], ledger["limits"], {
        (c["model"], c["requirement"]): (
            c["kind"], c["backend"], c["status"], c["exposure"], c["graph_sha256"],
            c["adequacy"], c.get("fair_exposure", {}).get("verdict"),
            c.get("cross_check", {}).get("engine_sha256"), c.get("cross_check", {}).get("status"),
            c["coverage"]["status"], [p["status"] for p in c["coverage"]["probes"]])
        for c in ledger["cells"]
    })


def _repeat_status(run):
    return {(c["model"], c["requirement"]): c["status"] for c in run["repeat"]["cells"]}


def run(db, selected, *, reviews, backend, seconds, product_limit, expected_version=None,
        checks=None, _snapshot=None):
    from . import project_checks
    from .gates import assess

    if backend not in ("portable", "dual"):
        raise ValueError("expected portable or dual")
    row = _version_row(db)
    snapshot = _Snapshot(row) if _snapshot is None else _snapshot
    if row != snapshot.row:
        raise ValueError("campaign changed since selection, please replan")
    revision = snapshot.revision
    with _mount(db, snapshot, selected) as path:
        if expected_version is not None and revision != expected_version:
            raise ValueError("campaign expanded since selection, please replan")
        if checks is not None:
            jobs = project_checks.load(path, selected, checks, snapshot)

        def check():
            ledger = campaign.execute(path, selected, backend="native" if backend == "dual" else "portable",
                                      cross_check=backend == "dual", coverage=True, seconds=seconds,
                                      product_limit=product_limit, _snapshot=snapshot)
            return ledger, audit(path, ledger, selected, _snapshot=snapshot)

        first, summary = check()
        second, repeat_summary = check()
        repeated = _observations(first) == _observations(second)
        gates = assess(first, reviews=reviews, audited=True, repeated=repeated)
        payload = dict(ledger=first, audit=summary, repeat=second, repeat_audit=repeat_summary,
                       repeated=repeated, reviews=reviews, gates=gates)
        repeats = _repeat_status(payload)
        for row in gates:
            row["repeat_status"] = repeats[row["model"], row["requirement"]]
        if checks is not None:
            evidence = project_checks.execute(jobs, checks, snapshot.digest, seconds=seconds,
                                              product_limit=product_limit)
            graphs = {spec["model"]: graph for spec, graph, _, _ in jobs}
            project_checks.validate(evidence, first, snapshot, graphs)
            payload["checks"] = evidence
        # Never append an experiment to a different snapshot after a concurrent edit.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        if _version_row(db) != snapshot.row:
            raise ValueError("campaign expanded during run, please replan")
        run_id = db.execute("INSERT INTO runs(version,digest,payload) VALUES(?,?,?)",
                            (revision, *_record(payload))).lastrowid
    return dict(run_id=run_id, version=revision, **payload)


def regress(before, after):
    report = campaign.compare_ledgers(before["ledger"], after["ledger"])
    report.update(baseline_run=before["run_id"], candidate_run=after["run_id"])
    def index(run):
        return {(c["model"], c["requirement"]): c for c in run["gates"]}
    old, new = index(before), index(after)
    first_repeat, last_repeat = _repeat_status(before), _repeat_status(after)
    for entry in report["changes"]:
        key = entry["model"], entry["requirement"]
        entry["baseline_gated"] = old.get(key, {}).get("status")
        entry["candidate_gated"] = new.get(key, {}).get("status")
        entry["baseline_repeat_status"] = first_repeat.get(key)
        entry["candidate_repeat_status"] = last_repeat.get(key)
        if last_repeat.get(key) == "Violated" and entry["candidate_status"] != "Violated":
            entry["review_reasons"].append("repeat-violated")
            report["review_queue"].append(dict(model=key[0], requirement=key[1],
                change=entry["change"], reason="repeat-violated",
                action="Replay the counterexample in the candidate repeat ledger."))
        if key in new and new[key]["status"] == "Inconclusive":
            entry["review_reasons"].append("gates-incomplete")
            report["review_queue"].append(dict(model=key[0], requirement=key[1],
                change=entry["change"], reason="gates-incomplete",
                action="Inspect the failed or missing gates in the candidate report."))
    return report
