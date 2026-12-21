"""Re-audit selected single-model checkpoints across cumulative project revisions."""

from collections import OrderedDict
import json

from . import assurance, project


def _basis(manifest, model):
    return project._encode(dict(manifest, models=[model]))


class ReplaySession:
    """Return historical raw answers for unchanged models in a read transaction.

    Callers supply the exact original version and run IDs. This never promotes
    a claim or substitutes an old approval for a current one. Only complete,
    reproducible single-model runs are eligible. No cache is written to disk.
    """

    def __init__(self, *, max_bytes=16 * 1024 * 1024):
        if type(max_bytes) is not int or max_bytes < 0:
            raise ValueError("expected nonnegative replay cache budget")
        self._limit = max_bytes
        self._used = 0
        self._entries = OrderedDict()

    def _remember(self, key, binding, results):
        size = sum(len(v.encode()) for v in (*binding, results) if isinstance(v, str))
        if key in self._entries:
            self._used -= self._entries.pop(key)[2]
        if size <= self._limit:
            while self._used + size > self._limit:
                self._used -= self._entries.popitem(last=False)[1][2]
            self._entries[key] = (binding, results, size)
            self._used += size

    def answers(self, db, sources, *, expected_version):
        """Map model to requirement answers from its specified (version, run_id)."""
        if not db.in_transaction:
            raise ValueError("replay requires a transaction")
        current = project._Snapshot(project._version_row(db))
        if current.revision != expected_version:
            raise ValueError("campaign changed before replay")
        if not sources or not sources.keys() <= current.models.keys():
            raise ValueError("expected explicit current model selection")
        answers = {}
        for model, (version, run_id) in sources.items():
            spec = current.models[model]
            basis = _basis(current.manifest, spec)
            if any(type(x) is not int or x <= 0 for x in (version, run_id)):
                raise ValueError("invalid replay source")
            row = db.execute(
                "SELECT v.digest,v.manifest,r.digest,r.payload,e.packet FROM runs r "
                "JOIN versions v ON r.version=v.id JOIN evidence e ON e.digest=? "
                "WHERE r.id=? AND r.version=?", (spec["sha256"], run_id, version)).fetchone()
            if not row:
                raise ValueError("missing replay source or evidence")
            key = model, version, run_id
            # Re-read every byte, including ledger, repeat and both audits.
            # Never trust metadata alone, even if a digest field is unchanged.
            binding = (basis, *row)
            cached = self._entries.get(key)
            if cached and cached[0] == binding:
                self._entries.move_to_end(key)
                results = cached[1]
            else:
                snapshot = project._Snapshot((version, *row[:2]))
                if (model not in snapshot.models or
                        _basis(snapshot.manifest, snapshot.models[model]) != basis):
                    raise ValueError("model or contract changed since checkpoint")
                run = project.get_run(db, run_id)
                if run["audit"]["models"] != [model] or run["repeated"] is not True:
                    raise ValueError("expected one repeated model")
                with project._mount(db, snapshot, [model]) as path:
                    assurance._audit_run(path, run, _snapshot=snapshot)
                results = project._encode({cell["requirement"]: cell["result"]
                                           for cell in run["ledger"]["cells"]})
                self._remember(key, binding, results)
            # Do not expose objects retained by a subsequent cache hit.
            answers[model] = json.loads(results)
        return answers
