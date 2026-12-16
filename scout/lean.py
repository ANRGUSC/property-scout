"""Lift mined SDDE state/step formulas to run theorems over the pinned Aeneas translation."""

import re, hashlib, shutil, subprocess, os
from .__main__ import read, write
from .patterns import render
from .adapters import fingerprint

HASH = {
    "model-check/src/kernel.rs": "c3217ce52092189da5eb8c7220b19f7c1c340d1e17f3ca08befe985879475e0d",
    "proofs/Kernel.lean": "03c9a63fad20969b48a4ef77c061345f14cc6e2baa6a1965663bad8618f1d21d",
    "proofs/Runtime.lean": "f2a5cb1a671d77b7a46ea48a024cb9cc2b599b47f536736420284c7e7ca4b5a6",
}


def local(f, mode, s="s"):
    if isinstance(f, str):
        en = re.fullmatch(r"enabled\(do (\w+)\)", f)
        if en:
            return f"(enabled {mode} {s} {en[1]})"
        if f.startswith("do "):
            if s != "s":
                raise ValueError("next action unsupported")
            return f"(a == {f[3:]})"
        key, v = f.split("=")
        val = "" if v in ("true", "false") else ".val"
        return f"({s}.{key}{val} == {v})"
    op, *args = f
    if op == "next" and s == "s":
        return local(args[0], mode, "t")
    xs = [local(x, mode, s) for x in args]
    if op == "not":
        return f"(!{xs[0]})"
    if op == "implies":
        return f"(!{xs[0]} || {xs[1]})"
    return "(" + {"and": " && ", "or": " || "}[op].join(xs) + ")"


def lift(root, directory, out):
    for name, h in HASH.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != h:
            raise ValueError("pinned source or translation mismatch: " + name)
    if out.exists():
        raise ValueError("use a fresh output directory")
    out.mkdir(parents=True)
    shutil.copy(root / "proofs/Runtime.lean", out)
    shutil.copy(root / "LICENSE", out / "SDDE-LICENSE")
    src = (root / "proofs/Kernel.lean").read_text()
    src = "import Runtime\n" + src[src.index("namespace kernel") :]
    src = src.replace("@[discriminant isize]\n", "").replace(
        "ok (s.time < 2#u8)", "ok (decide (s.time < 2#u8))"
    )
    (out / "Extracted.lean").write_text(src)
    lines = ["""import Extracted
open kernel Action
deriving instance DecidableEq for State
deriving instance DecidableEq for Action
set_option linter.unusedVariables false
set_option maxHeartbeats 16000000
set_option maxRecDepth 10000
def startState : State := ⟨0#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩
structure Execution (d : Bool) where
  s : Nat → State
  a : Nat → Action
  start : s 0 = startState
  valid : ∀ i, step d (s i) (a i) = some (some (s (i+1)))
def enabled (d : Bool) (s : State) (a : Action) : Bool :=
  ((step d s a).bind id).isSome
"""]
    manifest = []
    for case, mode in [("off", "false"), ("on", "true")]:
        path = directory / case
        meta = read(path / "driver.json")
        r = read(path / "report.json.gz")
        if (
            meta["source_sha256"] != HASH["model-check/src/kernel.rs"]
            or meta["scenario"] != case
            or r["graph"] != fingerprint(read(path / "graph.json.gz"))
        ):
            raise ValueError("wrong model input")
        region = []
        for row in (path / "snapshots.txt").read_text().splitlines():
            if not row.startswith("S\t"):
                continue
            obj = dict(x.split("=") for x in row.split("\t")[2].split(","))
            seq = [
                obj[k]
                for k in [
                    "time",
                    "buyer",
                    "seller",
                    "outcome",
                    "escrow",
                    "buyer_paid",
                    "seller_paid",
                ]
            ]
            if not all(re.fullmatch(r"true|false|\d+", v) for v in seq):
                raise ValueError("not a state")
            region.append(
                "⟨" + ",".join(x + "#u8" if x.isdigit() else x for x in seq) + "⟩"
            )
        namespace = "Deadline" if case == "on" else "Base"
        lines.append(
            "namespace "
            + namespace
            + "\ndef region : List State := [\n  "
            + ",\n  ".join(region)
            + "]"
        )
        lines.append(
            "def actions := [Idle, Tick, BuyerFunds, SellerFunds, BuyerApproves, Refund]"
        )
        picked = []
        for c in r["relations"]:
            b = r["relation_checks"][c["id"]]
            if b["verdict"] != "Verified" or b["cover"] != "Violated":
                continue
            if (
                render(c["ast"]) != c["formula"]
                or c["ast"][0] != "always"
                or fingerprint(c["ast"])[:14] != c["id"]
            ):
                raise ValueError("unsupported formula")
            body = local(c["ast"][1], mode)
            k = "claim_" + c["id"]
            lines.append(
                f"-- {c['formula']}\ndef {k} (s : State) (a : Action) (t : State) : Bool :=\n  {body}"
            )
            picked.append(k)
            manifest.append(
                dict(
                    mode=case,
                    id=c["id"],
                    formula=c["formula"],
                    name=namespace + ".proof_" + k,
                    kind=c["kind"],
                )
            )
        if not picked:
            raise ValueError("no supported obligations")
        cond = " &&\n  ".join(k + " s a t" for k in picked)
        lines.append(f"""
def holds (s : State) (a : Action) (t : State) : Bool :=
  {cond}
def checkEdge (s : State) (a : Action) : Bool :=
  match step {mode} s a with
  | none => false
  | some none => true
  | some (some t) => decide (t ∈ region) && holds s a t
theorem closed : startState ∈ region ∧ ∀ s ∈ region, ∀ a ∈ actions, checkEdge s a = true := by
  decide +kernel
variable (r : Execution {mode})
theorem advance (i : Nat) (ih : r.s i ∈ region) :
    r.s (i+1) ∈ region ∧ holds (r.s i) (r.a i) (r.s (i+1)) = true := by
  have ha : r.a i ∈ actions := by cases r.a i <;> decide
  have h := closed.2 _ ih _ ha
  simpa [checkEdge, r.valid i, Bool.and_eq_true] using h
theorem reached (i : Nat) : r.s i ∈ region := by
  induction i with
  | zero => rw [r.start]; exact closed.1
  | succ i ih => exact (advance r i ih).1
""")
        for k in picked:
            index = picked.index(k)
            projection = (
                "h" + ".1" * (len(picked) - index - 1) + (".2" if index else "")
            )
            lines.append(f"""theorem proof_{k} (i : Nat) :
    {k} (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact {projection}
#print axioms proof_{k}
""")
        lines.append("end " + namespace)
    (out / "Scout.lean").write_text("\n".join(lines))
    write(out / "theorems.json", manifest)
    log = []
    for f in ("Runtime", "Extracted", "Scout"):
        p = subprocess.run(
            ["lean", "-o", f + ".olean", f + ".lean"],
            cwd=out,
            env={**os.environ, "LEAN_PATH": "."},
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=180,
        )
        log.append(p.stdout)
        (out / "check.log").write_text("".join(log))
        if p.returncode or "sorryAx" in p.stdout:
            raise RuntimeError(
                "Lean rejected certificate, inspect " + str(out / "check.log")
            )
    print(len(manifest), "kernel-checked theorems over the pinned SDDE extraction")
