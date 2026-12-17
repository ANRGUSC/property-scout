"""Native transition exporters with one shared, checked finite graph encoding."""
import hashlib
import json
import re
import subprocess
import sys
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory


def python_program(spec):
    nullable = spec["form"] == "nullable"
    return f'''import sys
import source as model

states = list(model.{spec["state_type"]})
actions = list(model.{spec["action_type"]})
if ([s.name for s in states] != {spec["states"]!r}
        or [a.name for a in actions] != {spec["actions"]!r}):
    raise ValueError("enum aliases or declaration drift")
pairs = [(s, a) for s in states for a in actions]
for s, a in (reversed(pairs) if len(sys.argv) > 1 else pairs):
    target = model.{spec["function"]}(s, a)
    if target is None and {nullable}:
        print(-1)
    elif type(target) is type(s):
        print(states.index(target))
    else:
        raise ValueError("expected a member of the state enum")
'''


def script_program(spec, name):
    return f'''import {{states, actions, {spec["function"]} as transition}} from "./{name}";
if (JSON.stringify([states, actions]) !== JSON.stringify({json.dumps([spec["states"],spec["actions"]])}))
    throw Error("declaration drift");
const pairs = states.flatMap(s => actions.map(a => [s, a]));
if (process.argv.length > 2) pairs.reverse();
for (const [s, a] of pairs) {{
    const target = transition(s, a);
    if (target === null) console.log(-1);
    else if (states.includes(target)) console.log(states.indexOf(target));
    else throw Error("expected a state or null");
}}
'''


def java_program(spec):
    owner, func = spec["owner"], spec["function"]
    return f'''class ScoutDriver {{
    public static void main(String[] args) {{
        var states = {owner}.State.values();
        var actions = {owner}.Action.values();
        if (states.length != {len(spec['states'])} || actions.length != {len(spec['actions'])})
            throw new IllegalStateException("enum declaration drift");
        int count = states.length * actions.length;
        for (int i = 0; i < count; ++i) {{
            int pair = args.length > 0 ? count - 1 - i : i;
            var target = {owner}.{func}(states[pair / actions.length], actions[pair % actions.length]);
            System.out.println(target == null ? -1 : target.ordinal());
        }}
    }}
}}
'''


def native_program(spec, name):
    cpp = spec["language"] == "cpp"
    states = ", ".join(("State::" if cpp else "")+s for s in spec["states"])
    actions = ", ".join(("Action::" if cpp else "")+a for a in spec["actions"])
    ns, na = len(spec["states"]), len(spec["actions"])
    fn = spec["function"]
    call = {
        "total": f"State target = {fn}(s, a);",
        "out": f"""State target = (State)-1;
        int enabled = {fn}(s, a, &target);
        if (!enabled) {{ puts("-1"); continue; }}
        if (enabled != 1) return 2;""",
        "optional": f"""auto result = {fn}(s, a);
        if (!result) {{ puts("-1"); continue; }}
        State target = *result;""",
    }[spec["form"]]
    return f'''#include <stdio.h>
#include "{name}"
int main(int argc, char **argv) {{
    (void)argv;
    const State states[] = {{{states}}};
    const Action actions[] = {{{actions}}};
    for (int i = 0; i < {ns * na}; ++i) {{
        int pair = argc > 1 ? {ns * na - 1} - i : i;
        State s = states[pair / {na}];
        Action a = actions[pair % {na}];
        {call}
        int j = 0;
        while (j < {ns} && states[j] != target) ++j;
        if (j == {ns}) {{ fputs("unknown state\\n", stderr); return 3; }}
        printf("%d\\n", j);
    }}
    return 0;
}}
'''


def program(spec):
    """Return source filename, driver filename, text, build argv and run argv."""
    lang = spec["language"]
    if lang == "python":
        return ("source.py", "driver.py", python_program(spec), [],
                [sys.executable, "-E", "-s", "driver.py"])
    if lang in {"javascript", "typescript"}:
        name = "source.mts" if lang == "typescript" else "source.mjs"
        return name, "driver.mjs", script_program(spec, name), [], ["node", "driver.mjs"]
    if lang == "java":
        name = spec["owner"] + ".java"
        return (name, "ScoutDriver.java", java_program(spec),
                ["java", "com.sun.tools.javac.Main", "-proc:none", name, "ScoutDriver.java"],
                ["java", "-cp", ".", "ScoutDriver"])
    if lang not in ("c", "cpp"):
        raise ValueError("unknown finite language")
    source, driver = "source."+lang, "driver."+lang
    build = ["cc", "-std=c11"] if lang == "c" else ["c++", "-std=c++17"]
    return (source, driver, native_program(spec, source),
            build + ["-Werror=return-type", driver, "-o", "driver"], ["./driver"])


def table(raw, spec):
    ns, na = len(spec["states"]), len(spec["actions"])
    lines = raw.splitlines()
    if len(lines) != ns * na or any(not re.fullmatch("-1|0|[1-9][0-9]?", s) for s in lines):
        raise ValueError("expected exactly one target per state/action pair")
    values = list(map(int, lines))
    if any(v >= ns or (v < 0 and spec["form"] == "total") for v in values):
        raise ValueError("target outside the declared state set")
    return values


def reachable(spec, values):
    """Retain disabled actions in the vocabulary, never as artificial self-loops."""
    states, actions = spec["states"], spec["actions"]
    initial = states.index(spec["initial"])
    ids = {initial: 0}
    pending = deque([initial])
    rows = []
    while pending:
        i = pending.popleft()
        choices = []
        for j, action in enumerate(actions):
            dest = values[i*len(actions)+j]
            if dest == -1:
                continue
            if dest not in ids:
                ids[dest] = len(ids)
                pending.append(dest)
            choices.append(dict(name=action, to=ids[dest], truth=[]))
        rows.append(dict(truth=["state="+states[i]], actions=choices))
    return rows, ["state="+s for s in states]


def run_finite(src, spec, out, command):
    name, driver, code, build, run = program(spec)
    source = src.read_bytes()
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/name).write_bytes(source)
        (work/driver).write_text(code, encoding="utf8")
        try:
            if build:
                command(build, work)
            raw = command(run, work, 30)
            values = table(raw, spec)
            if table(command(run, work, 30), spec) != values:
                raise ValueError("non-repeatable driver output")
            if table(command(run + ["reverse"], work, 30), spec)[::-1] != values:
                raise ValueError("transition output depends on evaluation order")
        except subprocess.TimeoutExpired as exc:
            raise ValueError("finite driver timed out") from exc
    (out/driver).write_text(code, encoding="utf8")
    (out/"snapshots.txt").write_text(raw)
    rows, names = reachable(spec, values)
    meta = dict(api=spec, scenario="default", storage_fault=False, driver=driver,
                source_sha256=hashlib.sha256(source).hexdigest(),
                driver_sha256=hashlib.sha256((out/driver).read_bytes()).hexdigest(),
                source_name=name, build=build, run=run, repeatable=True, reverse_checked=True,
                pairs=len(values), enabled_pairs=sum(v != -1 for v in values))
    return rows, names, meta


def replay_program(g, spec, report, diff, emit):
    """Bind a separate SDK model to the original table without using the graph as input."""
    cards = {c["id"]: c for c in report["cards"]}
    if diff is None:
        candidates = {k: c["trials"][c["assumption"]]["verdict"] for k, c in cards.items()}
    else:
        candidates = {k: v["verdict"] for k, v in diff["queries"].items()}
    ids = [k for k in report["shortlist"] if k in candidates]
    # Exercise negative verdicts as well as successful ones.
    ids += [k for k, v in candidates.items() if v == "Violated" and k not in ids][:3]
    values = dict(PROPERTIES=emit(report, ids), STATES=repr(spec["states"]),
                  ACTIONS=repr(spec["actions"]), INITIAL=repr(spec["initial"]),
                  VERDICTS=repr({k: candidates[k] for k in ids}),
                  REACHABLE=repr([r["truth"][0].split("=", 1)[1] for r in g["rows"]]))
    template = (Path(__file__).parent/"templates"/"finite_replay.py.in").read_text()
    return re.sub(r"@([A-Z]+)@", lambda m: values[m[1]], template)
