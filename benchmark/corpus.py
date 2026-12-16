"""Metadata only. Read pinned archival documents, never run project code."""
import argparse
import csv
import hashlib
import json
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = json.loads((ROOT / "pins.json").read_text())
REPOS = {"django": "django/django", "curl": "curl/curl-www",
         "mozilla": "mozilla/foundation-security-advisories",
         "jenkins": "jenkins-infra/jenkins.io", "cve": "CVEProject/cvelistV5"}
CUTOFF = "2021-01-01"
DEV = {"django", "mozilla"}
EVAL = {"curl", "jenkins"}
DOMAINS = {"F": "Finite policy", "H": "History / progress", "D": "Data semantics",
           "Q": "Resource cost", "M": "Memory semantics", "E": "Environment",
           "R": "Relational / statistical"}
FIELDS = ["id", "project", "published", "cwe", "source", "fix", "test", "symbol"]


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def cve_path(cid):
    require(re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,}", cid), "invalid CVE ID")
    _, year, number = cid.split("-")
    return f"cves/{year}/{number[:-3]}xxx/{cid}.json"


def project_record(obj, cid):
    meta = obj["cveMetadata"]
    require(meta["state"] == "PUBLISHED" and meta["cveId"] == cid, cid)
    cna = obj["containers"]["cna"]
    require(any(d["lang"].startswith("en") and d["value"].strip()
                for d in cna["descriptions"]), "missing description")
    labels = " ".join(d.get("cweId") or d["description"]
                      for t in cna.get("problemTypes", []) for d in t["descriptions"])
    match = re.search(r"CWE-\d+", labels)
    return meta["datePublished"][:10], match[0] if match else ""


def read(name):
    with (ROOT / name).open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def split(row):
    project, published = row["project"], row["published"]
    require(date.fromisoformat(published).isoformat() == published, "date format")
    if project in DEV and published < CUTOFF:
        return "dev"
    if project in EVAL and CUTOFF <= published < "2026-01-01":
        return "eval"
    raise ValueError("publication date or project crosses split")


def validate(rows, annotations):
    ids, fixes = set(), set()
    for r in rows:
        cid = r["id"]
        cve_path(cid)
        require(cid not in ids, "duplicate ID")
        ids.add(cid)
        split(r)
        require(re.fullmatch(r"(?:CWE-\d+)?", r["cwe"]), "CWE")
        for field in ("source", "test"):
            path = r[field]
            require(re.fullmatch(r"[A-Za-z0-9_./-]*", path) and
                    ".." not in path and not path.startswith("/"), "path")
        require(r["source"], "missing advisory")
        if r["project"] in ("django", "curl"):
            require(re.fullmatch("[0-9a-f]{40}", r["fix"]) and
                    r["fix"] not in fixes, "missing or shared fix")
            fixes.add(r["fix"])
            require(not r["test"] or r["test"].startswith("tests/"), "test")
            require(not r["symbol"] or (r["test"] and
                    re.fullmatch("test_\\w+", r["symbol"])), "symbol")
        else:
            require(not any(r[k] for k in ("fix", "test", "symbol")), "tier")
    labels = {a["id"]: a for a in annotations}
    require(len(labels) == len(annotations) and set(labels) ==
            {r["id"] for r in rows if r["fix"]}, "annotation join")
    for a in annotations:
        require(a["domain"] in DOMAINS and a["obligation"].strip(), "annotation")
    return [dict(r, split=split(r), **{k: labels.get(r["id"], {}).get(k, "")
                 for k in ("obligation", "domain")}) for r in rows]


def load():
    for name, digest in json.loads((ROOT / "lock.json").read_text()).items():
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name)
    return validate(read("records.csv"), read("annotations.csv"))


def evidence(project, text, cid, fix):
    """Closed inclusion rules for the published fix link or fixed-release stanza."""
    if project == "django":
        stanza = text.partition(':cve:`' + cid[4:] + '`')[2].partition(':cve:`')[0]
        return f"<{fix}>" in stanza
    if project == "curl":
        m = re.search(r"Fixed-in: https://github.com/curl/curl/commit/([a-f0-9]{7,40})", text, re.I)
        return bool(m and fix.startswith(m[1]) and cid in text)
    if project == "mozilla":
        return bool(re.search(r"^fixed_in:\s*\n *- Firefox [\d.]+", text, re.M)
                    and re.search(r"^  " + cid + ":", text, re.M))
    for block in re.split("^- id: ", text, flags=re.M)[1:]:
        if (re.search(r"^  cve: .*\b" + cid + r"\b", block, re.M)
                and re.search(r"""^    fixed: ['"]?[0-9]""", block, re.M)):
            return True
    return False


def git(directory, *args):
    return subprocess.check_output(["git", "-C", directory, *args], text=True)


def rebuild(base, manifest, out):
    """Recompute metadata from Git objects for a frozen sampling frame."""
    documents = {}
    rows = []
    for link in manifest:
        cid, project = link["id"], link["project"]
        path = cve_path(cid)
        obj = json.loads(git(base / REPOS["cve"], "show", PINS["cve"] + ":" + path))
        published, cwe = project_record(obj, cid)
        source, fix = link["source"], link["fix"]
        key = (project, source)
        if key not in documents:
            documents[key] = git(base / REPOS[project], "show", PINS[project] + ":" + source)
        require(evidence(project, documents[key], cid, fix), cid + " advisory")
        if fix:
            require(re.fullmatch("[a-f0-9]{40}", fix), cid)
            directory = base / (project + "/" + project)
            git(directory, "cat-file", "-e", fix + "^{commit}")
            test = link['test']
            if test:
                changed = git(directory, "diff", "--no-renames", "--name-only", fix+"^", fix)
                require(test in changed.splitlines(), cid + " path")
                if link["symbol"]:
                    body = git(directory, "show", fix + ":" + test)
                    require(re.search(r"def\s+" + link["symbol"] + r"\b", body), cid + " test")
        rows.append(dict(link, published=published, cwe=cwe))
    validate(rows, read("annotations.csv"))
    with out.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="parent of owner/repo Git archives")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    rebuild(args.base, read("records.csv"), args.out)
