"""Stage reviewed analyze artifacts as explicit campaign inputs, without running code."""

import gzip
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import zlib

from .adapters import fingerprint
from .campaign import (DIMENSIONS, obj, plan, read_local, string, unique, validate_digest,
                       validate_graph_packet, without_duplicates)
from .generate import project, rust_rows, trie


LIMIT = 64 * 1024 * 1024


def _read(folder, name, *, compressed=False):
    path = (folder / name).resolve()
    if not path.is_relative_to(folder) or not path.is_file():
        raise ValueError(f"missing or nonlocal artifact: {name}")
    if path.stat().st_size > LIMIT:
        raise ValueError(f"artifact exceeds 64 MiB: {name}")
    try:
        with (gzip.open if compressed else open)(path, "rb") as src:
            data = src.read(LIMIT + 1)
    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise ValueError(f"invalid compressed artifact: {name}") from exc
    if not data or len(data) > LIMIT:
        raise ValueError(f"empty or oversized artifact: {name}")
    return data


def _project(raw, api, schema):
    if schema is not None:
        if (api["kind"] != "reducer" or not isinstance(schema, list) or not schema
                or not all(isinstance(s, str) and s.strip() for s in schema)
                or len(set(schema)) != len(schema)):
            raise ValueError("state_schema requires distinct reducer predicates")
    if api["kind"] == "rawnode":
        # trie() interprets observations by truthiness. Check the typed
        # exporter contract first, including repeated keys inside a schedule.
        for line in raw.splitlines():
            events = json.loads(line, object_pairs_hook=without_duplicates)
            if not isinstance(events, list) or not events:
                raise ValueError("expected a nonempty recorded schedule")
            for i, event in enumerate(events):
                obj(event, ("Action", "Facts"))
                facts = event["Facts"]
                if (not isinstance(facts, dict) or any(type(v) is not bool for v in facts.values())
                        or (i == 0 and event["Action"] != "")):
                    raise ValueError("invalid recorded schedule observation")
                if i:
                    string(event["Action"])
        rows, names = trie(raw)
    else:
        rows, names = rust_rows(raw, api, schema)
    return project(rows, names, api)[0]


def _scenario(root, spec):
    relative = Path(string(spec["scenario"]))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("expected a relative scenario directory")
    folder = (root / relative).resolve()
    if not folder.is_relative_to(root) or not folder.is_dir():
        raise ValueError("expected a local scenario directory")
    meta = json.loads(_read(folder, "driver.json"), object_pairs_hook=without_duplicates)
    obj(meta, ("api", "scenario", "storage_fault", "source_sha256", "driver",
               "driver_sha256", "repeatable"))
    api = meta["api"]
    kind = api["kind"]
    if kind not in ("reducer", "prepare-vote", "rawnode"):
        raise ValueError("unsupported scenario kind")
    driver = "driver.go" if kind == "rawnode" else "driver.rs"
    if (meta["driver"] != driver or meta["repeatable"] is not True
            or type(meta["storage_fault"]) is not bool
            or (kind != "rawnode" and meta["storage_fault"])
            or not isinstance(api["scenarios"], list)
            or string(meta["scenario"]) not in api["scenarios"]):
        raise ValueError("inconsistent scenario metadata")
    validate_digest(meta["source_sha256"])
    if hashlib.sha256(_read(folder, driver)).hexdigest() != meta["driver_sha256"]:
        raise ValueError("driver digest mismatch")
    snapshots = _read(folder, "snapshots.txt")
    graph = json.loads(_read(folder, "graph.json.gz", compressed=True),
                       object_pairs_hook=without_duplicates)
    if not isinstance(graph, dict) or graph.get("format") != "scout/1":
        raise ValueError("expected a scout/1 scenario graph")
    validate_graph_packet(graph)
    rebuilt = _project(snapshots.decode("utf-8"), api, spec.get("state_schema"))
    graph_digest = fingerprint(graph)
    if fingerprint(rebuilt) != graph_digest:
        raise ValueError("graph differs from snapshot projection")
    proof = dict(id=spec["id"], kind=kind, scenario=meta["scenario"],
                 storage_fault=meta["storage_fault"], driver_sha256=meta["driver_sha256"],
                 recorded_source_sha256=meta["source_sha256"], metadata_sha256=fingerprint(meta),
                 snapshots_sha256=hashlib.sha256(snapshots).hexdigest(), graph_sha256=graph_digest)
    return graph, proof


def _save(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def stage(recipe_path, destination):
    """Build a fresh campaign only after reproducing every selected projection."""
    recipe_path = Path(recipe_path).resolve()
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"expected a fresh destination: {destination}")
    recipe = read_local(recipe_path.parent, recipe_path.name)
    obj(recipe, ("schema", "component", "models", "requirements"))
    if recipe["schema"] != "scout-stage/1":
        raise ValueError("expected a scout-stage/1 recipe")
    models = unique(recipe["models"], ("scenario", "revision", "bounds", *DIMENSIONS),
                    ("state_schema",))
    manifest = dict(schema="scout-campaign/1", component=string(recipe["component"]),
                    requirements=recipe["requirements"], models=[])
    evidence = []
    destination.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        out = Path(temp)
        (out / "models").mkdir()
        for key, spec in models.items():
            try:
                graph, provenance = _scenario(recipe_path.parent, spec)
            except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"invalid scenario {key}: {exc}") from exc
            path = f"models/{key}.json"
            _save(out / path, graph)
            manifest["models"].append(dict(id=key, path=path, sha256=provenance["graph_sha256"],
                                           **{k: spec[k] for k in ("revision", "bounds", *DIMENSIONS)}))
            evidence.append(provenance)
        _save(out / "campaign.json", manifest)
        plan(out / "campaign.json", list(models))
        digest = fingerprint(manifest)
        _save(out / "provenance.json", dict(schema="scout-stage-provenance/1",
                                            recipe_sha256=fingerprint(recipe), manifest_sha256=digest,
                                            models=evidence))
        # Reserve exclusively, then publish the validated manifest last.
        destination.mkdir()
        try:
            for name in ("models", "provenance.json", "campaign.json"):
                (out / name).rename(destination / name)
        except OSError:
            shutil.rmtree(destination)
            raise
    return dict(manifest=str(destination / "campaign.json"), manifest_sha256=digest,
                models=list(models))
