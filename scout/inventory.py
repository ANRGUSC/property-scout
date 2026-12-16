"""Read-only source reconnaissance. Produces evidence for observation design."""

from pathlib import Path
import re, subprocess
from collections import Counter

TAGS = {
    "identity": r"\b(?:tx_?id|request_?id|epoch|term|round|ballot|sequence|seq|nonce|msg_?id|node_?id|version|origin|key)\b",
    "action": r"(?:\b(?:emit|add|send|broadcast|report|unicast|on_frame|on_event|on_timer|step|apply|propose|next_state|deliver|dispatch|enqueue|receive|commit|ack|vote)\b|Action::|Event::)",
    "scheduler": r"\b(?:retry|timeout|tick|lose|loss|drop|crash|partition|restart|recover|timer|fairness|weak|strong|heal|lossy|idle)\b",
    "authority": r"\b(?:must|shall|never|eventually|at most|only if|requires?|exactly once|guarantees?|assert|expect|ensure|invariant|assert_eq)\b",
    "model": r"\b(?:Model|Formula|Atom|reachable|always|ltl|leads_to|Invariant|prop|step|init_states|successors)\b",
    "guard": r"\b(?:if|unless|match|guard|require|case|when)\b",
}


def scan(path):
    root = Path(path).resolve()
    p = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    rev = p.stdout.strip() if not p.returncode else None
    hits = []
    n = 0
    tokens = Counter()
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if any(
            s.startswith(".")
            or s in ("target", "vendor", "node_modules", "dist", "build", "__pycache__")
            for s in rel.parts
        ):
            continue
        if f.is_symlink() or f.suffix.lower() not in (
            ".go",
            ".rs",
            ".py",
            ".c",
            ".cpp",
            ".h",
            ".hpp",
            ".java",
            ".js",
            ".ts",
            ".mjs",
            ".md",
            ".proto",
            ".tla",
        ):
            continue
        if f.stat().st_size > 2_000_000:
            continue
        n += 1
        for line, raw in enumerate(f.read_text(errors="replace").splitlines(), 1):
            norm = re.sub(r"([a-z])([A-Z])", r"\1 \2", raw[:400]).replace("_", " ")
            tags = [k for k, v in TAGS.items() if re.search(v, norm, re.I)]
            if not tags:
                continue
            hits.append(
                dict(path=str(rel), line=line, tags=tags, text=raw.strip()[:220])
            )
            if "action" in tags or "model" in tags:
                tokens.update(
                    re.findall(
                        r'(?:emit|add|[Aa]tom|[Ss]tep|[Ii]nvariant|[Rr]eachable)\s*\(\s*["\x27]([^"\x27]{1,70})',
                        raw,
                    )
                )
    return dict(
        root=root.name,
        revision=rev,
        files=n,
        hits=hits,
        labels=tokens.most_common(),
        caution="Lexical leads only. Check object identity, persistence, observer and intended requirements independently.",
    )
