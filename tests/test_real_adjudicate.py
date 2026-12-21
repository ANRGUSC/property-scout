"""Corrupt individual fields of a small synthetic campaign and require rejection."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import evaluation.real
from evaluation.real import adjudicate as judge


def single_slot(policy, cap, state, action):
    if action in ("clear", "take"):
        return (), state[0] if state and action == "take" else None
    return (action,), None


class TestAdjudication(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        (self.data / "histories").mkdir()
        (self.data / "py_impl.py").write_bytes(b"fixture")
        predicted = {"keepsA": "Verified", "takesMin": "Verified", "keepsOld": "Violated",
                     "clears": "Verified", "drain": "Verified"}
        oracle = SimpleNamespace(policies=lambda: ["sample"], step=single_slot,
                                 expectations=lambda p, c: predicted)
        self.enterContext(patch.object(evaluation.real, "oracle", oracle, create=True))
        self.enterContext(patch.multiple(judge, HERE=self.data, LANGUAGES={"py": "py"},
                                         POLICIES=("sample",)))
        self.predictions = {"sample": {str(c): predicted.copy() for c in range(1, 4)}}
        self.save("predictions.json", self.predictions)
        self.records = []
        for word in judge.HISTORIES:
            state, removed = (), None
            for letter in word:
                state, removed = single_slot("sample", 1, state, judge.COMMANDS[letter])
            self.records.append([list(state), removed])
        self.assertEqual(len(self.records), 781)
        self.graph = judge.graph_for(judge.transitions("sample", "sample", 1,
                                                       self.records, single_slot))
        models = []
        for c in range(1, 4):
            name = f"py_sample_{c}"
            self.save(f"histories/{name}.json", self.records)
            self.save(f"{name}.json", self.graph)
            models.append(dict(id=name, path=f"{name}.json",
                               machine="sample", representation="py", configuration=f"cap{c}",
                               revision="sha256:" + sha256(b"fixture").hexdigest(),
                               bounds=f"capacity {c}, keys A B C, actions A B C take clear",
                               sha256=sha256(judge.canonical(self.graph).encode()).hexdigest()))
        self.campaign = dict(schema="scout-campaign/1", component="Bounded containers",
                             models=models, requirements=judge.requirements())
        self.save("campaign.json", self.campaign)

    def save(self, name, obj):
        (self.data / name).write_text(json.dumps(obj), encoding="utf-8")

    def rejects(self, name, obj, message):
        self.save(name, obj)
        with self.assertRaisesRegex(ValueError, message):
            judge.audit(self.data)

    def test_correct_fixture(self):
        self.assertEqual(judge.audit(self.data),
                         dict(models=3, claims=15, verified=12, violated=3, histories=2343,
                              states=12, actions=60))

    def test_wrong_configuration(self):
        self.campaign["models"][0]["configuration"] = "cap2"
        self.rejects("campaign.json", self.campaign, "campaign.models")

    def test_alias_history(self):
        self.records[-1][1] = "A"
        self.rejects("histories/py_sample_1.json", self.records, "XXXX")

    def test_missing_history(self):
        self.rejects("histories/py_sample_1.json", self.records[:-1], "781 histories")

    def test_bad_destination_type(self):
        self.graph["rows"][0]["actions"][0]["to"] = True
        self.rejects("py_sample_1.json", self.graph, "graph.*to")

    def test_bad_observation(self):
        self.graph["rows"][1]["actions"][3]["truth"].remove("removedA")
        self.rejects("py_sample_1.json", self.graph, "graph.*truth")

    def test_bad_prediction(self):
        self.predictions["sample"]["3"]["keepsOld"] = "Verified"
        self.rejects("predictions.json", self.predictions, "predictions.*keepsOld")

    def test_substituted_claim(self):
        self.campaign["requirements"][0]["formula"][1][2][1] = "hasB"
        self.rejects("campaign.json", self.campaign, "requirements.*formula")

    def test_bad_trigger(self):
        self.campaign["requirements"][4]["trigger"] = "empty"
        self.rejects("campaign.json", self.campaign, "requirements.*trigger")

    def test_wrong_revision(self):
        self.campaign["models"][1]["revision"] = "stale"
        self.rejects("campaign.json", self.campaign, "models.*revision")

    def test_duplicate_json(self):
        (self.data / "predictions.json").write_text('{"sample":0,"sample":1}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            judge.audit(self.data)
