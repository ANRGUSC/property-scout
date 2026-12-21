"""Small hand-written lasso examples for the bounded queue judge."""
import unittest

if __package__:
    from . import judge
else:
    import judge


def push(n):
    return {"slot": 0, "action": "push", "to": n}


def pop(n):
    return {"slot": 1, "action": "pop", "to": n}


def tick(n):
    return {"slot": 2, "action": "tick", "to": n}


def batch():
    return {
        "post": {"verdict": "Verified"},
        "progress": {"verdict": "Violated", "trace": {
            "start": 0, "prefix": [push(1)], "cycle": [tick(1)]
        }},
        "possible": {"verdict": "Verified"},
    }


class JudgeTests(unittest.TestCase):
    def test_valid_batch(self):
        answers = {"cap01": batch(), "cap02": batch()}
        answers["cap01"]["progress"]["trace"].update(
            prefix=[pop(0), tick(0), push(1), pop(0), push(1)], cycle=[push(1)])
        answers["cap02"]["progress"]["trace"].update(
            cycle=[push(2), push(2), pop(1), tick(1)])
        self.assertEqual(judge.audit(answers), 2)

    def test_model_keys_and_bounds(self):
        for answers in ({}, {"cap1": batch()}, {"cap02": batch()},
                        {"cap01": batch(), "cap03": batch()},
                        {f"cap{i:02d}": batch() for i in range(1, 50)}):
            with self.assertRaises(ValueError):
                judge.audit(answers)

    def test_exact_claims(self):
        for key in ("post", "progress", "possible"):
            answers = batch()
            answers[key]["verdict"] = "Verified" if key == "progress" else "Violated"
            with self.assertRaises(ValueError):
                judge.audit({"cap01": answers})
            del answers[key]
            with self.assertRaises(ValueError):
                judge.audit({"cap01": answers})
        with self.assertRaises(ValueError):
            judge.audit({"cap01": dict(batch(), extra={})})

    def test_invalid_lassos(self):
        for changes in (
            {"start": False}, {"start": 1}, {"prefix": None}, {"cycle": []},
            {"prefix": [push(True)]}, {"prefix": [push(2)]},
            {"prefix": [dict(push(1), slot=False)]},
            {"cycle": [dict(tick(1), slot=-1)]},
            {"cycle": [dict(tick(1), action="push")]},
            {"cycle": [tick(0)]}, {"cycle": [pop(0)]},
            {"cycle": [pop(0), push(1)]},
            {"prefix": [], "cycle": [push(1), pop(0)]},
            {"prefix": [push(1), pop(0)], "cycle": [tick(0)]},
        ):
            answers = batch()
            answers["progress"]["trace"].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                judge.audit({"cap01": answers})

    def test_missing_trace(self):
        answers = batch()
        del answers["progress"]["trace"]
        with self.assertRaises(ValueError):
            judge.audit({"cap01": answers})

    def test_capacity_specific_replay(self):
        answers = {"cap01": batch(), "cap02": batch()}
        answers["cap02"]["progress"]["trace"]["cycle"] = [push(1)]
        with self.assertRaises(ValueError):
            judge.audit(answers)


if __name__ == "__main__":
    unittest.main()
