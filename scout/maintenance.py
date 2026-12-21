"""Read-only project diagnostics and no-clobber SQLite backups."""

from contextlib import closing
import hashlib
from importlib import metadata, resources
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from time import monotonic
import tomllib

from . import campaign, engine, portable, project
from .adapters import fingerprint
from .audit import audit
from .gates import assess


COMMANDS = {
    "doctor": "Test the installation and optionally audit a project in read-only mode",
    "backup": "Save a consistent standalone SQLite snapshot of a live project",
    "restore": "Verify a standalone snapshot and restore it to a new database",
}


def register(sub):
    for name, description in COMMANDS.items():
        cmd = sub.add_parser(name, help=description, description=description)
        if name == "doctor":
            cmd.add_argument("database", nargs="?", type=Path)
            cmd.add_argument("--require-native", action="store_true",
                             help="execute smoke tests on both configured native engines")
        else:
            cmd.add_argument("source", type=Path)
            cmd.add_argument("destination", type=Path, help="new file in an existing directory")
            if name == "restore":
                cmd.add_argument("--sha256", help="expected SHA-256 from the backup receipt")


def _reader(path):
    db = sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("BEGIN")
    return db


def _schema(db):
    if db.execute("PRAGMA user_version").fetchone() != (1,):
        raise ValueError("expected Property Scout database schema 1")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    with closing(sqlite3.connect(":memory:")) as reference:
        reference.executescript(project._SCHEMA)
        for table in ("versions", "evidence", "runs"):
            for pragma in ("table_xinfo", "foreign_key_list"):
                query = f"PRAGMA {pragma}({table})"
                if table not in tables or db.execute(query).fetchall() != reference.execute(query).fetchall():
                    raise ValueError(f"incompatible database table {table}")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("broken database reference")
    return tables


def _audit_run(path, run):
    for ledger, summary in (("ledger", "audit"), ("repeat", "repeat_audit")):
        if audit(path, run[ledger], run[summary]["models"]) != run[summary]:
            raise ValueError(f"stored {summary} differs from replay")
    repeated = project._observations(run["ledger"]) == project._observations(run["repeat"])
    if run["repeated"] is not repeated:
        raise ValueError("stored repeat agreement differs from evidence")
    gates = assess(run["ledger"], reviews=run["reviews"], audited=True, repeated=repeated)
    repeats = project._repeat_status(run)
    for row in gates:
        row["repeat_status"] = repeats[row["model"], row["requirement"]]
    if fingerprint(gates) != fingerprint(run["gates"]):
        raise ValueError("stored gates differ from evidence")


def _inspect(db, *, replay=False):
    tables = _schema(db)
    evidence = 0
    for digest, packet in db.execute("SELECT digest,packet FROM evidence"):
        project._decode(digest, packet)
        evidence += 1
    versions = dict(db.execute("SELECT id,digest FROM versions"))
    if not versions:
        raise ValueError("no campaign versions")
    for number in versions:
        with project.mounted(db, number) as (_, path, manifest):
            if replay:
                campaign.plan(path, [s["id"] for s in manifest["models"]])
    runs = 0
    for run in project.history(db):
        for ledger, summary in (("ledger", "audit"), ("repeat", "repeat_audit")):
            if (run[ledger]["manifest_sha256"] != versions[run["version"]]
                    or run[summary]["ledger_sha256"] != fingerprint(run[ledger])):
                raise ValueError(f"invalid evidence link in run {run['run_id']}")
        if replay:
            with project.mounted(db, run["version"]) as (_, path, _):
                _audit_run(path, run)
        runs += 1
    counts = dict(schema_version=1, versions=len(versions), evidence=evidence, runs=runs)
    batch_tables = {"scout_batches", "scout_checkpoints"}
    if tables & batch_tables:
        if not batch_tables <= tables:
            raise ValueError("incomplete batch schema")
        from . import batch

        batch.validate(db)
        for table in batch_tables:
            counts[table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    return counts


def _sidecars(path):
    return any(os.path.lexists(str(path) + suffix) for suffix in ("-wal", "-shm", "-journal"))


def _copy(source, destination, *, restoring, sha256=None):
    source = Path(source).resolve(strict=True)
    target = Path(destination)
    if not source.is_file():
        raise ValueError("expected a regular SQLite file")
    if target.name.endswith(("-wal", "-shm", "-journal")):
        raise ValueError("reserved SQLite sidecar filename")
    if os.path.lexists(target) or _sidecars(target):
        raise FileExistsError(f"choose a new filename without SQLite sidecars: {target}")
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "snapshot"
        staged.touch(mode=0o600)
        if restoring:
            if _sidecars(source):
                raise ValueError("expected a standalone snapshot, use backup on a live database")
            shutil.copyfile(source, staged)
        else:
            def progress(status, remaining, total):
                if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and monotonic() > deadline:
                    raise TimeoutError("database busy, retry backup later")

            with closing(_reader(source)) as src, closing(sqlite3.connect(staged)) as out:
                # Pin the read transaction so WAL writers cannot restart the backup indefinitely.
                src.execute("SELECT count(*) FROM sqlite_master").fetchone()
                deadline = monotonic() + 30
                src.backup(out, pages=256, progress=progress)
                out.execute("PRAGMA journal_mode=DELETE")
        with staged.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if sha256 is not None and digest != sha256:
                raise ValueError("snapshot SHA-256 mismatch")
        with closing(_reader(staged)) as db:
            if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise ValueError("expected standalone snapshot, use backup first")
            counts = _inspect(db)
        # Same-filesystem link is atomic and cannot overwrite a racing creator.
        if _sidecars(target):
            raise FileExistsError("destination acquired SQLite sidecars")
        os.link(staged, target)
        return dict(destination=str(target), sha256=digest, **counts)


def backup(source, destination):
    return _copy(source, destination, restoring=False)


def restore(source, destination, *, sha256=None):
    return _copy(source, destination, restoring=True, sha256=sha256)


def _smoke(check):
    graph = dict(format="scout/1", mode="Terminal", initial=[0],
                 atoms={"on": "state", "off": "state"}, rows=[dict(truth=["on"], actions=[])])
    for kind in ("ltl", "recover"):
        jobs = [(("always", "on"), ()), (("eventually", "off"), ())] if kind == "ltl" else [
            ("on", ()), ("off", ())]
        options = {"backend": "stateright"} if check is engine.run and kind == "recover" else {}
        answers = check(graph, jobs, kind=kind, seconds=10, **options)
        if [answers[job]["verdict"] for job in jobs] != ["Verified", "Violated"]:
            raise RuntimeError(f"failed {kind} smoke test")


def doctor(database=None, *, require_native=False):
    root = resources.files("scout")
    for data in ("viewer.html", "templates/export.rs.in", "templates/network.rs.in", "templates/raft.go.in"):
        if not root.joinpath(data).read_bytes():
            raise RuntimeError(f"empty package asset {data}")
    config = Path(__file__).resolve().parents[1] / "pyproject.toml"
    version = (tomllib.loads(config.read_text(encoding="utf-8"))["project"]["version"]
               if config.is_file() else metadata.version("property-scout"))
    _smoke(portable.run)
    native = {}
    for kind in ("ltl", "recover"):
        try:
            native[kind] = campaign.engine_identity(kind)
        except (ValueError, OSError) as exc:
            if require_native:
                raise
            native[kind] = str(exc)
    if require_native:
        _smoke(engine.run)
    report = dict(version=version, python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                  portable_sha256=campaign.portable_identity(), portable_tested=True,
                  native=native, native_tested=require_native)
    if database is not None:
        with closing(_reader(database)) as db:
            report["database"] = _inspect(db, replay=True)
    return report


def dispatch(a, parser):
    try:
        if a.task == "doctor":
            result = doctor(a.database, require_native=a.require_native)
        elif a.task == "backup":
            result = backup(a.source, a.destination)
        else:
            result = restore(a.source, a.destination, sha256=a.sha256)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError,
            AttributeError, OverflowError, ImportError, sqlite3.Error) as exc:
        parser.exit(2, f"{a.task}: {exc}\n")
