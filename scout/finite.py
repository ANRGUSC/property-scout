"""Read-only recognition of small, self-contained finite state machines.

Only declaration syntax is recognized. The generated programs call the original
transition function. No transition body is translated or guessed.
"""
import ast
import re

LANGUAGES = {".py": "python", ".c": "c", ".cpp": "cpp", ".cc": "cpp",
             ".cxx": "cpp", ".java": "java", ".js": "javascript",
             ".mjs": "javascript", ".ts": "typescript", ".mts": "typescript"}
IDENT = r"[A-Za-z_][A-Za-z_0-9]*"


def valid(names):
    return (0 < len(names) <= 32 and len(set(names)) == len(names)
            and all(isinstance(n, str) and re.fullmatch(IDENT, n) for n in names))


def python_specs(code):
    try:
        module = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return
    enums = {}
    for node in module.body:
        if not isinstance(node, ast.ClassDef) or node.decorator_list or len(node.bases) != 1:
            continue
        if ast.unparse(node.bases[0]) not in {"Enum", "IntEnum", "StrEnum",
                                            "enum.Enum", "enum.IntEnum", "enum.StrEnum"}:
            continue
        members = []
        for stmt in node.body:
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                continue
            if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name)):
                break
            members.append(stmt.targets[0].id)
        else:
            if valid(members):
                enums[node.name] = members
    for node in module.body:
        if not isinstance(node, ast.FunctionDef) or node.decorator_list:
            continue
        a = node.args
        params = a.posonlyargs + a.args
        if len(params) != 2 or a.kwonlyargs or a.vararg or a.kwarg:
            continue
        if not all(isinstance(p.annotation, ast.Name) for p in params):
            continue
        s, a = [p.annotation.id for p in params]
        if s == a or s not in enums or a not in enums:
            continue
        ret = ast.unparse(node.returns).replace(" ", "") if node.returns else ""
        if ret not in {s, s+"|None", "None|"+s, f"Optional[{s}]", f"typing.Optional[{s}]"}:
            continue
        yield dict(function=node.name, line=node.lineno, state_type=s, action_type=a,
                   states=enums[s], actions=enums[a], form="total" if ret == s else "nullable")


def blank_comments(s, literals=True):
    # Keep newlines and offsets stable for source locations.
    def mask(m):
        if not literals and m[0][0] in "'\"`":
            return m[0]
        return re.sub(r"[^\n]", " ", m[0])
    return re.sub(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`''',
                  mask, s, flags=re.S)


def script_specs(code):
    text = blank_comments(code, literals=False)
    skeleton = blank_comments(code)
    arrays = []
    for name in ("states", "actions"):
        m = re.search(rf"\bexport\s+const\s+{name}\s*=\s*(\[[^\]]*\])", skeleton)
        if not m:
            return
        try:
            values = ast.literal_eval(text[m.start(1):m.end(1)])
        except (SyntaxError, ValueError, RecursionError):
            return
        if not isinstance(values, list) or not valid(values):
            return
        arrays.append(values)
    for m in re.finditer(r"\bexport\s+function\s+(step|transition|advance|reduce|nextState)\s*"
                         rf"\(\s*{IDENT}(?:\s*:\s*{IDENT})?\s*,\s*{IDENT}(?:\s*:\s*{IDENT})?\s*\)"
                         r"\s*(?::\s*[\w |]+)?\s*\{", skeleton):
        yield dict(function=m[1], states=arrays[0], actions=arrays[1],
                   form="nullable", line=code.count("\n", 0, m.start())+1)


def compiled_specs(code, lang):
    text = blank_comments(code)
    info = {}
    if lang == "java":
        if re.search(r"\bpackage\s+", text):
            return
        owner = re.search(rf"\bclass\s+({IDENT})\s*\{{", text)
        if not owner:
            return
        info["owner"] = owner[1]
    for typ, field in [("State", "states"), ("Action", "actions")]:
        if lang == "c":
            pattern = rf"\btypedef\s+enum(?:\s+{IDENT})?\s*\{{([^{{}}]*)\}}\s*{typ}\s*;"
        else:
            prefix = r"enum\s+class" if lang == "cpp" else "enum"
            pattern = rf"\b{prefix}\s+{typ}\s*\{{([^{{}}]*)\}}"
        matches = re.findall(pattern, text)
        if len(matches) != 1:
            return
        values = [v.strip() for v in matches[0].strip().rstrip(";").rstrip(",").split(",")]
        if not valid(values):
            return
        info[field] = values
    params = rf"State\s+{IDENT}\s*,\s*Action\s+{IDENT}"
    patterns = {
        "c": [("total", "State", params),
              ("out", "(?:bool|int)", params+rf"\s*,\s*State\s*\*\s*{IDENT}")],
        "cpp": [("total", "State", params), ("optional", r"std::optional\s*<\s*State\s*>", params)],
        "java": [("nullable", r"static\s+State", params)],
    }
    for form, ret, args in patterns[lang]:
        for m in re.finditer(rf"\b{ret}\s+({IDENT})\s*\(\s*{args}\s*\)\s*\{{", text):
            yield dict(**info, function=m[1], form=form, line=code.count("\n", 0, m.start())+1)


def recognize(path, rel):
    lang = LANGUAGES.get(path.suffix)
    if not lang:
        return
    try:
        code = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return
    if lang == "python":
        matches = python_specs(code)
    elif lang in {"javascript", "typescript"}:
        matches = script_specs(code)
    else:
        matches = compiled_specs(code, lang)
    for info in matches:
        yield dict(kind="finite", language=lang, path=str(rel), scenarios=["default"],
                   initial=info["states"][0], **info)
