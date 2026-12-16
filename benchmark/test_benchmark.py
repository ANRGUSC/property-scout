import unittest
from benchmark import corpus, study, calibration, harvest


class Audit(unittest.TestCase):
    def setUp(self):
        self.rows = corpus.load()

    def test_frame(self):
        self.assertEqual(len(self.rows), 1000)
        self.assertEqual(sum(bool(r["fix"]) for r in self.rows), 100)
        dev, ev = ([r for r in self.rows if r["split"] == s] for s in ["dev", "eval"])
        self.assertTrue({r["project"] for r in dev}.isdisjoint(r["project"] for r in ev))
        self.assertLess(max(r["published"] for r in dev), min(r["published"] for r in ev))
        self.assertEqual(len(study.packet(self.rows)), 50)

    def test_bad_frame(self):
        rows, labels = corpus.read("records.csv"), corpus.read("annotations.csv")
        for field, bad in [("published", "2023-01-01"), ("id", rows[1]["id"]),
                           ("source", "../outside"), ("fix", rows[1]["fix"])]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                corpus.validate([dict(rows[0], **{field: bad})]+rows[1:], labels)
        with self.assertRaises(ValueError):
            corpus.validate(rows, labels[1:])

    def test_record(self):
        cid = "CVE-2018-12345"
        self.assertEqual(corpus.cve_path(cid), "cves/2018/12xxx/"+cid+".json")
        obj = dict(cveMetadata=dict(cveId=cid, state="PUBLISHED", datePublished="2018-05-01T09:10:00Z"),
                   containers=dict(cna=dict(descriptions=[dict(lang="en", value="historical entry")])))
        self.assertEqual(corpus.project_record(obj, cid), ("2018-05-01", ""))
        obj["cveMetadata"]["state"] = "REJECTED"
        with self.assertRaises(ValueError):
            corpus.project_record(obj, cid)

    def test_fixed_version_is_local_to_issue(self):
        text = "- id: a\n  cve: CVE-2024-1234\n- id: b\n  cve: CVE-2024-2345\n    fixed: '3.0'\n"
        self.assertFalse(corpus.evidence("jenkins", text, "CVE-2024-1234", ""))
        self.assertTrue(corpus.evidence("jenkins", text, "CVE-2024-2345", ""))

    def test_documents(self):
        cid = "CVE-2019-1234"
        self.assertTrue(corpus.evidence("mozilla", "fixed_in:\n- Firefox 70\n  "+cid+":", cid, ""))
        self.assertTrue(corpus.evidence("django", ":cve:`2019-1234` <abc>", cid, "abc"))
        self.assertFalse(corpus.evidence("django", ":cve:`2019-1234` :cve:`2019-1235` <abc>", cid, "abc"))
        self.assertTrue(corpus.evidence("curl", cid+" Fixed-in: https://github.com/curl/curl/commit/1234567", cid, "12345678"))

    def test_archives(self):
        text = "- id: x\n  cve: CVE-2024-1234, CVE-2024-2345\n    fixed: 1.1\n- id: y\n  cve: CVE-2024-3456"
        self.assertEqual(list(harvest.stanzas("jenkins", "path", text)), [("CVE-2024-1234", "path", "")])
        self.assertFalse(list(harvest.stanzas("mozilla", "path", "  CVE-2019-1234:")))
        pool = [dict(stamp=str(i), id=str(i), fix=str(i//2)) for i in range(6)]
        self.assertEqual([r["id"] for r in harvest.select(pool, 3, True)], ["5", "3", "1"])
        self.assertEqual(harvest.select(pool, 2, False), harvest.select(pool[::-1], 2, False))
        with self.assertRaises(ValueError):
            harvest.select(pool, 4, True)

    def test_packet(self):
        p = study.packet(self.rows)
        self.assertFalse(any("CVE-" in line for line in p.values()))
        ans = dict(model="test", runner="fixture", prompt_sha256="0"*64, input_tokens=500,
                   output_tokens=200, seconds=1, predictions={k: list("DEF") for k in p})
        self.assertEqual(study.submission(self.rows, ans)["n"], 50)
        for change in ({"seconds": 301}, {"input_tokens": 8193}, {"predictions": {}}):
            with self.assertRaises(ValueError):
                study.submission(self.rows, ans | change)
        ans["predictions"][next(iter(p))] = list("DDD")
        with self.assertRaises(ValueError):
            study.submission(self.rows, ans)

    def test_controls(self):
        self.assertEqual(len(calibration.controls()), 4)
        self.assertEqual(calibration.archive()["auto"]["errors"], 1)
        with self.assertRaises(ValueError):
            calibration.chain([("submit",)])

    def test_denominators(self):
        s = study.study()
        self.assertIsNone(s["historical"]["false_alarm_rate"])
        self.assertEqual(s["groups"]["all"]["test_paths"], 58)
        self.assertEqual(s["groups"]["all"]["finite_with_test"], 7)
        self.assertEqual(sum(s["groups"]["all"]["domain"].values()), 100)
        self.assertEqual(s["groups"]["mozilla"]["detailed"], 0)


if __name__ == "__main__":
    unittest.main()
