import json
import shutil
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from scout.generate import discover, generate, trie, fields
from scout.workflow import effects
from scout.lean import local


class Automatic(unittest.TestCase):
    def test_nonscalar_excluded(self):
        self.assertFalse(fields("pub struct S {pub ready:bool, queue: Vec<u8>}", "S"))
        self.assertFalse(fields("pub struct S {pub x: String}", "S"))

    def test_shared_prefix_inconsistent(self):
        with self.assertRaises(ValueError):
            trie(
                "\n".join(
                    json.dumps([{"Action": "", "Facts": {"p": b}}])
                    for b in [True, False]
                )
            )

    def test_lean_translation(self):
        self.assertEqual(
            local(["implies", "do Refund", ["next", "outcome=2"]], "true"),
            "(!(a == Refund) || (t.outcome.val == 2))",
        )
        self.assertEqual(local("enabled(do Tick)", "false"), "(enabled false s Tick)")
        with self.assertRaises(ValueError):
            local(["next", "do Tick"], "false")

    @unittest.skipUnless(shutil.which("rustc"), "rustc")
    def test_new_reducer_and_frozen_measurements(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "unexpected.rs"
            src.write_text("""
#[derive(Clone,Copy,Default)]
pub struct Snapshot {pub pending:bool, pub value:u8}
pub enum Cmd {Send, Ack}
pub fn process(mut s:Snapshot, a:Cmd) -> Option<Snapshot> {
  match a {
    Cmd::Send if !s.pending => s.pending=true,
    Cmd::Ack if s.pending => {s.value=7;s.pending=false;},
    _ => return None,
  }
  Some(s)
}
""")
            (spec,) = discover(root)
            self.assertEqual(spec["actions"], ["Send", "Ack"])
            g, _, _ = generate(root, spec, "default", root / "driver")
            self.assertEqual(len(g["rows"]), 4)
            self.assertIn("value=7", g["atoms"])
            self.assertTrue(any(c["args"] == ["do Ack", "value=7"] for c in effects(g)))
            src.write_text(src.read_text().replace("value=7", "value=8"))
            schema = [k for k, v in g["atoms"].items() if v == "state"]
            h, _, _ = generate(root, spec, "default", root / "mut", schema=schema)
            self.assertEqual(g["atoms"], h["atoms"])
            self.assertFalse(any("value=7" in r["truth"] for r in h["rows"]))
            self.assertEqual(len(h["rows"]), 4)

    def test_unsupported(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "bad.rs"
            f.write_text(
                "pub struct S {pub n:u8} pub enum A {Do(u8)} pub fn f(s:S,a:A)->Option<S>{None}"
            )
            self.assertFalse(list(discover(Path(tmp))))
