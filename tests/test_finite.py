"""Control models only. No historical fixtures or project checkouts are executed."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scout.adapters import fingerprint
from scout.generate import discover, generate
from scout.finite_driver import table
from scout.workflow import effects

ROOT = Path(__file__).resolve().parents[1] / "examples" / "finite"
LANGS = {"python", "c", "cpp", "java", "javascript", "typescript"}
REFERENCE = "90bf35a853f3ed1064b56673c3138480abe61649c3d91f6df34e3a022767fee4"


def command(root, out, *flags, code=0):
    process = subprocess.run([sys.executable, "-m", "scout", "analyze", str(root),
                              "-o", str(out), *flags], capture_output=True, text=True)
    if process.returncode != code:
        raise AssertionError(process.stdout + process.stderr)
    return process


class Finite(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.root = self.path / "project"
        self.root.mkdir()

    def test_read_only(self):
        marker = self.path / "imported"
        source = (ROOT/"python/print_job.py").read_text()
        (self.root/"job.py").write_text(f"open({str(marker)!r}, 'w').close()\n"+source)
        command(self.root, self.path/"plan", "--plan")
        self.assertFalse(marker.exists())
        self.assertEqual({s["language"] for s in discover(ROOT)}, LANGS)
        self.assertIn("multiple interfaces", command(ROOT, self.path/"many", code=2).stderr)

    def test_malformed_or_unrelated(self):
        (self.root/"x.c").write_text("int main(void) {return 0;}")
        (self.root/"x.cpp").write_text("/*"+(ROOT/"cpp/print_job.cpp").read_text()+"*/")
        (self.root/"x.java").write_text("package example;\n"+(ROOT/"java/PrintJob.java").read_text())
        (self.root/"x.py").write_text("def handle(x, y): return y")
        (self.root/"broken.py").write_text("def fail(")
        (self.root/"x.js").write_text((ROOT/"javascript/print_job.js").read_text().replace(
            '"Draft", "Queued"', '"Draft", "Draft"'))
        self.assertEqual(list(discover(self.root)), [])

    def test_table_validation(self):
        spec, = discover(ROOT/"python")
        for invalid in ["", "-1\n"*8, "0\n"*9+"extra", "3\n"*9, "-2\n"*9]:
            with self.assertRaises(ValueError):
                table(invalid, spec)
        spec["form"] = "total"
        with self.assertRaises(ValueError):
            table("-1\n"*9, spec)

    def test_initial_and_dormant_states(self):
        plan = self.path/"plan"
        command(ROOT/"python", plan, "--plan", "--initial-state", "Done")
        spec, = json.loads((plan/"plan.json").read_text())
        g, _, _ = generate(ROOT/"python", spec, "default", self.path/"out")
        self.assertEqual(g["rows"], [dict(truth=["state=Done"], actions=[])])
        self.assertEqual(len(g["atoms"]), 6)
        command(ROOT/"python", self.path/"bad", "--plan", "--initial-state", "X", code=2)

    def test_bad_targets_aliases_and_order(self):
        original = (ROOT/"python/print_job.py").read_text()
        for src, message in [
            (original.replace("return None", "return 0"), "expected a member"),
            (original.replace("Done = auto()", "Done = Queued"), "aliases"),
            (original.replace("    if s == Phase.Draft and a == Event.Submit:",
                              "    global n\n    n = globals().get('n', 0) + 1\n    if n == 1:"),
             "evaluation order"),
        ]:
            (self.root/"job.py").write_text(src)
            spec, = discover(self.root)
            with self.assertRaisesRegex((RuntimeError, ValueError), message):
                generate(self.root, spec, "default", self.path/"driver")

    def test_direct_returns(self):
        for lang, code in [
            ("c", "typedef enum {A,B} State; typedef enum {Flip} Action; "
                  "State run(State s, Action a) {return s==A ? B : A;}"),
            ("cpp", "enum class State {A,B}; enum class Action {Flip}; "
                    "State run(State s, Action a) {return s==State::A ? State::B : State::A;}"),
        ]:
            src = self.root / ("job."+lang)
            src.write_text(code)
            spec, = discover(self.root)
            g, _, _ = generate(self.root, spec, "default", self.path/lang)
            self.assertEqual([r["actions"][0]["to"] for r in g["rows"]], [1, 0])
            src.unlink()

    def test_same_native_graph(self):
        languages = set()
        for spec in discover(ROOT):
            lang = spec["language"]
            with self.subTest(lang=lang):
                out = self.path/lang
                g, p, meta = generate(ROOT, spec, "default", out)
                languages.add(lang)
                self.assertEqual(fingerprint(g), REFERENCE)
                self.assertEqual((meta["pairs"], meta["enabled_pairs"]), (9, 3))
                self.assertEqual(g["rows"][2]["actions"], [])
                self.assertTrue(meta["reverse_checked"])
                self.assertTrue(any(e["args"] == ["do Print", "state=Done"] for e in effects(g)))
                self.assertEqual(p["fair"], [])
                with self.assertRaisesRegex(ValueError, "drift"):
                    generate(ROOT, spec, "default", out, schema=["unexpected"])
        self.assertEqual(languages, LANGS)

    @unittest.skipUnless(os.getenv("SCOUT_SDK_TESTS"), "needs pinned Frontends and engine")
    def test_native_and_sdk(self):
        for lang in sorted(LANGS):
            with self.subTest(lang=lang):
                out = self.path/lang
                command(ROOT/lang, out)
                summary, = json.loads((out/"summary.json").read_text())
                print(json.dumps(summary, sort_keys=True), flush=True)
                self.assertEqual(summary["graph"], REFERENCE)
                self.assertEqual(summary["inconclusive"], 0)
                self.assertEqual(summary["sdk_reachability"], 3)
                self.assertGreater(summary["sdk_temporal"], 0)
                checks = json.loads((out/"default/frontend.json").read_text())
                self.assertEqual((checks["edges"], checks["real_edges"], checks["terminal_stutters"]),
                                 (4, 3, 1))
                self.assertTrue({"Verified", "Violated", "Witness"} <= set(checks["verdicts"].values()))
        # All languages express the same two edits. Check an equivalent rewrite as
        # well as a changed transition and compare independently frozen baselines.
        syntax = {
            "c": ("*out = ", ""),
            "cpp": ("return ", "State::"),
            "java": ("return ", "State."),
            "python": ("return ", "Phase."),
            "javascript": ("return ", '"'),
            "typescript": ("return ", '"'),
        }
        for lang, (prefix, qualifier) in syntax.items():
            for change in [False, True]:
                with self.subTest(lang=lang, change=change):
                    original, = (ROOT/lang).glob("*.*")
                    subject = self.root / (lang+str(change))
                    subject.mkdir()
                    text = original.read_text()
                    if change:
                        before, after = qualifier + "Done", qualifier + "Draft"
                    else:
                        before, after = "s", qualifier + "Queued"
                        if qualifier == '"':
                            after += '"'
                        if lang != "python":
                            before += ";"
                            after += ";"
                    self.assertEqual(text.count(prefix+before), 1)
                    (subject/original.name).write_text(text.replace(prefix+before, prefix+after))
                    compared = self.path/("compare-"+subject.name)
                    command(subject, compared, "--baseline", str(self.path/lang),
                            "--fail-on-change", code=int(change))
                    result, = json.loads((compared/"summary.json").read_text())
                    self.assertEqual(result["inconclusive"], 0)
                    if change:
                        self.assertGreater(result["changed"], 0)
                        self.assertGreater(result["top_hits"], 0)
                        self.assertNotEqual(result["graph"], REFERENCE)
                    else:
                        self.assertEqual(result["changed"], 0)
                        self.assertEqual(result["graph"], REFERENCE)
                    print(json.dumps(result, sort_keys=True), flush=True)
