"""Self-contained dashboard. Untrusted strings only enter textContent."""
import json
from .corpus import ROOT, DOMAINS, PINS, REPOS, FIELDS, load


def render():
    data = dict(columns=FIELDS+["split", "domain", "obligation"],
                domains=DOMAINS, repos=REPOS, pins=PINS)
    data["rows"] = [[r[c] for c in data["columns"]] for r in load()]
    return (ROOT/"template.html").read_text().replace("__DATA__", json.dumps(
        data, separators=(",", ":")).replace("<", r"\u003c"))
