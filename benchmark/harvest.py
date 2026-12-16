"""Regenerate the candidate ledger from the four pinned historical archives.

Read only maintainer-listed historical releases and CVE metadata. No repository
under study is built or run. The annotation sheet and test links are separate.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

from .corpus import PINS, REPOS, cve_path, git, project_record, read, require, split


def stanzas(project, path, text):
    if project == "mozilla" and re.search(r"^fixed_in:\s*\n *- Firefox [\d.]+", text, re.M):
        for cid in re.findall(r"^  (CVE-\d{4}-\d+):", text, re.M):
            yield cid, path, ""
    if project == "jenkins":
        for block in re.split(r"^- id: ", text, flags=re.M)[1:]:
            line = re.search(r"^  cve: (.+)$", block, re.M)
            fixed = re.search(r"""^    fixed: ['"]?[0-9]""", block, re.M)
            if line and fixed:
                cid = re.search(r"CVE-\d{4}-\d+", line[1])
                if cid:
                    yield cid[0], path, ""
    if project == "django":
        for block in text.split(':cve:`')[1:]:
            cid = block.split('`')[0]
            patch = re.search("<([a-f0-9]{40})>", block)
            if patch and re.match(r"20(1\d|20)-", cid):
                yield "CVE-" + cid, path, patch[1]
    if project == "curl":
        for line in text.splitlines():
            if re.search(r'^\s+"CVE-.*\|202[1-5]\d{4}\|', line):
                cid = line.split("|")[4]
                if re.fullmatch(r"CVE-202[1-5]-\d+", cid):
                    yield cid, f"docs/{cid}.md", ""


def sources(base, project):
    repo, rev = base / REPOS[project], PINS[project]
    if project in ("mozilla", "jenkins"):
        pattern = (r"announce/20(1[6-9]|20)/.*\.yml" if project == "mozilla" else
                   r"content/security/advisory/202[1-5]-.*\.adoc")
        paths = [s for s in git(repo, "ls-tree", "-r", "--name-only", rev).splitlines()
                 if re.fullmatch(pattern, s)]
    else:
        paths = ["docs/vuln.pm" if project == "curl" else "docs/releases/security.txt"]
    for path in paths:
        for cid, doc, fix in stanzas(project, path, git(repo, "show", rev + ":" + path)):
            if project == "curl":
                body = git(repo, "show", rev + ":" + doc)
                fix = re.search(r"Fixed-in: https://github.com/curl/curl/commit/([a-f0-9]+)", body, re.I)[1]
                fix = git(base/"curl/curl", "rev-parse", "--verify", fix+"^{commit}").strip()
            yield cid, doc, fix


def select(pool, count, detailed):
    if detailed:
        pool = sorted(pool, key=lambda r: (r["stamp"], r["id"]), reverse=True)
    else:
        pool = sorted(pool, key=lambda r: hashlib.sha256(r["id"].encode()).digest())
    used, result = set(), []
    for r in pool:
        key = r["fix"] or r["id"]
        if key not in used:
            used.add(key)
            result.append(r)
    require(len(result) >= count, "too few records for frozen quota")
    return result[:count]


def harvest(base):
    for project, quota in (("django", 50), ("curl", 50), ("mozilla", 600), ("jenkins", 300)):
        pool = []
        seen = set()
        for cid, source, fix in sources(base, project):
            if cid in seen:
                continue
            seen.add(cid)
            obj = json.loads(git(base / REPOS["cve"], "show", PINS["cve"]+":"+cve_path(cid)))
            if obj["cveMetadata"]["state"] != "PUBLISHED":
                continue
            day, cwe = project_record(obj, cid)
            if fix:
                desc = next(x for x in obj["containers"]["cna"]["descriptions"] if x["lang"].startswith("en"))
                if project not in desc["value"].lower():
                    continue
            row = dict(project=project, id=cid, published=day, cwe=cwe, source=source,
                       fix=fix, stamp=obj["cveMetadata"]["datePublished"])
            try:
                split(row)
            except ValueError:
                continue
            pool.append(row)
        yield from select(pool, quota, project in ("django", "curl"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    result = sorted(harvest(args.base), key=lambda r: r["id"])
    columns = ["id", "project", "published", "cwe", "source", "fix"]
    with args.output.open("w", newline="") as out:
        writer = csv.DictWriter(out, columns, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
    require([[r[k] for k in columns] for r in result] ==
            [[r[k] for k in columns] for r in read("records.csv")], "harvest differs from freeze")
