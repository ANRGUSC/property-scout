"""Render a campaign ledger as a self-contained, script-free review document."""

import json
from collections import Counter
from html import escape

_STATUSES = ("Verified", "Violated", "Inconclusive")
_REASONS = {
    "replay-counterexample": "Inspect counterexample",
    "resolve-inconclusive": "Resolve inconclusive check",
    "unexercised": "Trigger never reached",
    "coverage-vacuous": "Inspect vacuous occurrences",
    "coverage-inconclusive": "Review coverage limits",
    "cross-check-inconclusive": "Review inconclusive cross-check",
    "fair-execution-exposure-unchecked": "Check exposure under fairness",
}


def _text(value):
    if value is None:
        return "Not recorded"
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return escape(value)


def _facts(values):
    return ", ".join(f"<code>{_text(v)}</code>" for v in values) or "None"


def _fields(pairs):
    return "<dl>" + "".join(
        f"<dt>{_text(k)}</dt><dd>{_text(v)}</dd>" for k, v in pairs
    ) + "</dl>"


def _badge(status):
    return f'<span class="badge {status}">{status}</span>'


def _gate_index(gates, index):
    """Match each assessment to its raw evidence before showing a verdict."""
    if gates is None:
        return {}
    from .gates import GATE_NAMES

    assessments = {}
    for entry in gates:
        key = entry["model"], entry["requirement"]
        if key not in index or key in assessments:
            raise ValueError("unknown or duplicate gate assessment")
        cell = index[key][1]
        if entry["raw_status"] != cell["status"] or any(
            entry.get(k) != cell.get(k) for k in ("evidence_sha256", "requirement_sha256")
            if k in entry
        ):
            raise ValueError("gate assessment disagrees with the raw evidence")
        findings = entry["gates"]
        if set(findings) != set(GATE_NAMES) or any(
            item["status"] not in ("pass", "fail", "unknown")
            or not isinstance(item["reason"], str) or not item["reason"].strip()
            for item in findings.values()
        ):
            raise ValueError("expected a reason and status for each evidence gate")
        passed = all(item["status"] == "pass" for item in findings.values())
        if entry["status"] != (cell["status"] if passed else "Inconclusive"):
            raise ValueError("inconsistent gated verdict")
        assessments[key] = entry
    if assessments.keys() != index.keys():
        raise ValueError("missing gate assessment")
    return assessments


def _gate_table(assessment):
    findings = assessment["gates"]
    counts = Counter(item["status"] for item in findings.values())
    reviewer = (f'<p>Reviewer · {_text(assessment["reviewer"])}</p>'
                if assessment.get("reviewer") else "")
    rows = []
    for name, item in findings.items():
        status = item["status"]
        rows.append(f'<div><dt>{_text(name.replace("_", " ").capitalize())}'
                    f'<b class="{status}">{status}</b></dt><dd>{_text(item["reason"])}</dd></div>')
    return f"""
    <h4>Evidence gates · {counts['pass']} passed · {counts['fail']} failed · {counts['unknown']} unknown</h4>
    {reviewer}
    <dl class="gates">{''.join(rows)}</dl>"""


def _verdict(cell, assessment):
    if not assessment:
        return _badge(cell["status"])
    return (f'<div class="verdict"><strong>Gated</strong> {_badge(assessment["status"])}'
            f'<small>Raw model · <b>{cell["status"]}</b></small></div>')


def _stats(counts):
    return "".join(f'<span class="{s}"><b>{counts[s]}</b> {s}</span>' for s in _STATUSES)


def _matrix(index, models, requirements, review, assessments):
    headers = "".join(f'<th scope="col">{_text(m)}</th>' for m in models)
    rows = []
    for req in requirements:
        row = [f'<th scope="row">{_text(req)}</th>']
        for model in models:
            key = model, req
            if key not in index:
                row.append("<td>No result</td>")
                continue
            i, cell = index[key]
            note = "<small>Review</small>" if key in review else ""
            assessment = assessments.get(key)
            row.append(f'<td><a href="#check-{i}">{_verdict(cell, assessment)} {note}'
                       f'<span class="sr"> · {_text(req)} · {_text(model)}</span></a></td>')
        rows.append("<tr>" + "".join(row) + "</tr>")
    return f"""
    <section id="checks"><h2>Requirement matrix</h2>
    <p>Select a verdict to inspect the check and its assumptions.</p>
    <div class="scroll" role="region" tabindex="0" aria-label="Requirement matrix">
    <table><thead><tr><th scope="col">Requirement</th>{headers}</tr></thead>
    <tbody>{''.join(rows)}</tbody></table></div></section>"""


def _queue(index, review):
    items = []
    for key, reason in review:
        i, cell = index[key]
        items.append(f"""
        <li><a href="#check-{i}"><strong>{_text(cell['requirement'])}</strong>
        · {_text(cell['model'])}<small>{_text(_REASONS.get(reason, reason))}</small></a></li>""")
    content = "<ol>" + "".join(items) + "</ol>" if items else "<p>No items in this ledger.</p>"
    return f'<section id="review"><h2>Review queue <span>{len(items)}</span></h2>{content}</section>'


def _region_label(name, cell):
    return f'{name} · {_text(cell["requirement"])} · {_text(cell["model"])}'


def _trace(cell):
    # Legacy ledgers only store backend hops. Do not infer missing observations.
    trace = cell.get("trace")
    annotated = bool(trace)
    trace = trace or cell["result"].get("trace")
    if not trace:
        return "<p>This ledger has no counterexample trace.</p>"
    state = trace["start"]
    rows = []
    for part in ("prefix", "cycle"):
        for hop in trace[part]:
            action = "Stutter" if hop["slot"] == -1 else _text(hop["action"])
            details = ""
            if annotated:
                holds = hop.get("formula_holds")
                details = (f'<td>{_facts(hop["state_truth"])}</td>'
                           f'<td>{_facts(hop["step_truth"])}</td>'
                           f'<td>{"—" if holds is None else "True" if holds else "False"}</td>')
            failed = ('<span class="failure">Obligation failed</span>'
                      if hop.get("obligation_holds") is False else "")
            rows.append(f"""
                <tr class="{part}"><th scope="row">{len(rows)+1} · {part}{failed}</th>
                <td>{_text(state)}</td><td>{action} <small>slot {_text(hop["slot"])}</small></td>
                <td>{_text(hop['to'])}</td>{details}</tr>""")
            state = hop["to"]
    detail_headers = ("<th>State facts</th><th>Step facts</th><th>Formula</th>"
                      if annotated else "")
    parts = ["<h4>Counterexample</h4>"]
    if rows:
        parts.append(f"""
        <div class="scroll" role="region" tabindex="0" aria-label="{_region_label('Counterexample transitions', cell)}">
        <table><thead><tr><th>Step</th><th>From</th><th>Action</th><th>To</th>{detail_headers}</tr></thead>
        <tbody>{''.join(rows)}</tbody></table></div>""")
    if trace.get("cycle"):
        parts.append(f"<p>The cycle repeats from state {_text(state)}.</p>")
    elif trace.get("kind", cell.get("kind")) == "recover":
        parts.append(f"<p>From state {_text(state)} no path reaches the goal.</p>")
    else:
        parts.append(f"<p>The path ends at state {_text(state)}.</p>")
    if "trap_reachable_states" in trace:
        parts.append(f'<p>States reachable from this trap, including itself · '
                     f'{_text(trace["trap_reachable_states"])}</p>')
    if annotated:
        parts.append(f'<p>Facts at state {_text(state)} at the end of the trace · '
                     f'{_facts(trace["end_truth"])}</p>')
        if trace.get("cycle"):
            parts.append("<p>Each row shows the source state and outgoing step. "
                         "Formula evaluates the entire claim from that row onward.</p>")
            if any(hop.get("obligation_holds") is False
                   for part in ("prefix", "cycle") for hop in trace[part]):
                parts.append("<p>Obligation failed marks where the expression inside "
                             "<code>always</code> is false.</p>")
        for fair in trace.get("fairness", []):
            enabled = ("always" if fair["enabled_all"] else
                       "sometimes" if fair["enabled_any"] else "never")
            taken = "taken" if fair["taken"] else "never taken"
            parts.append(f'<p>In the cycle, <code>{_text(fair["step"])}</code> '
                         f'is {enabled} enabled and {taken}.</p>')
    else:
        parts.append("<p>Only backend transitions were recorded. State and step facts are unavailable.</p>")
    return "".join(parts)


def _coverage(cell):
    coverage = cell.get("coverage")
    if not coverage:
        return ""
    heading = f'<h4>Occurrence coverage · {_text(coverage["status"])}</h4>'
    rows = []
    for probe in coverage.get("probes", []):
        flag = ' class="Inconclusive"' if probe["status"] == "vacuous" else ""
        reason = probe.get("result", {}).get("reason")
        note = f"<small>{_text(reason)}</small>" if reason else ""
        rows.append(f"""<tr><th scope="row">{_text(probe["atom"])}</th>
        <td><code>{_text(probe["path"])}</code></td>
        <td>{_text(probe["replacement"])}</td><td{flag}>{_text(probe["status"])}{note}</td></tr>""")
    if not rows:
        return heading
    return heading + f"""
    <p>Each probe replaces one atom occurrence to strengthen the claim.
    The stronger claim holds for a vacuous occurrence and fails for a sensitive one.</p>
    <div class="scroll" role="region" tabindex="0" aria-label="{_region_label('Occurrence coverage probes', cell)}">
    <table><thead><tr><th>Atom</th><th>Formula path</th><th>Replacement</th><th>Outcome</th>
    </tr></thead><tbody>{''.join(rows)}</tbody></table></div>"""


def _check(i, cell, assessment):
    result = cell["result"]
    status = cell["status"]
    fair = cell.get("fairness")
    fairness = None if fair is None else ", ".join(
        f'{"Strong" if f["strong"] else "Weak"} on {f["step"]}' for f in fair
    ) or "None"
    kind = cell.get("kind")
    claim = {"recover": "AG EF", "ltl": "LTL"}.get(kind, kind)
    exposure = cell.get("exposure")
    trigger = cell.get("trigger")
    if cell.get("adequacy") == "no-trigger-declared":
        trigger = "None declared"
    assumptions = _fields([
        ("Logic", claim), ("Trigger", trigger),
        ("Reachable hits", "—" if exposure is None else exposure),
        ("Exposure", cell.get("adequacy")), ("Fairness", fairness),
    ])
    model = _fields([
        ("Revision", cell.get("revision")), ("Bounds", cell.get("bounds")),
        ("States", cell.get("graph_states")), ("Termination", cell.get("termination_mode")),
        ("Checker", cell.get("backend")),
        *((axis.title(), cell[axis]) for axis in ("machine", "representation", "configuration")
          if axis in cell),
    ])
    digests = [(key.title(), cell.get(key + "_sha256"))
               for key in ("requirement", "evidence", "graph")]
    extra = ""
    if status == "Inconclusive":
        extra = f'<p><strong>Reason</strong> · {_text(result.get("reason"))}</p>'
    elif status == "Violated":
        extra = _trace(cell)
    if "trap_states" in result:
        extra += f'<p>States with no path to the goal · {_text(result["trap_states"])}</p>'
    cross = cell.get("cross_check")
    if cross:
        digests.append(("Cross-check", cross.get("engine_sha256")))
        extra += f'<p><strong>Cross-check</strong> · {_text(cross["backend"])} · {_text(cross["status"])}'
        if cross.get("reason"):
            extra += f' · {_text(cross["reason"])}'
        extra += "</p>"
    if cell.get("fair_exposure"):
        evidence = cell["fair_exposure"]
        if evidence["verdict"] == "Violated":
            extra += "<p>A fair execution exercises the trigger. The ledger includes its witness.</p>"
        else:
            extra += f'<p>Fair exposure inconclusive · {_text(evidence.get("reason"))}</p>'
    extra += _coverage(cell)
    if assessment:
        repeat = assessment.get("repeat_status")
        if repeat and repeat != status:
            extra += (f"<p><strong>Repeat verdict differs · {_text(repeat)}</strong> "
                      "Inspect the second ledger in the exported run.</p>")
        extra += _gate_table(assessment)
    return f"""
    <article id="check-{i}" tabindex="-1">
    <div class="line"><h3>{_text(cell["requirement"])} <span>·</span> {_text(cell["model"])}</h3>
    {_verdict(cell, assessment)}</div>
    <p class="statement">{_text(cell.get("statement"))}</p>
    <p>Source · {_text(cell.get("reference"))}</p>
    <pre aria-label="Formula">{_text(cell.get("formula"))}</pre>
    <div class="columns">{assumptions}{model}</div>{extra}
    <div class="line"><details><summary>SHA-256 fingerprints</summary>{_fields(digests)}</details>
    <a href="#checks">Back to matrix ↑</a></div></article>"""


def _supplemental(evidence):
    if evidence is None:
        return ""
    specs = {spec["id"]: spec for spec in evidence["request"]["checks"]}
    articles = []
    for row in evidence["results"]:
        spec = specs[row["id"]]
        attempts = []
        for label, key in (("First observation", "first"), ("Repeat observation", "repeat")):
            attempt = row[key]
            if row["kind"] == "history":
                details = attempt.get("counts", attempt.get("reason"))
            else:
                details = attempt
            attempts.append((label, details))
        sources = _fields([("Check SHA-256", row["spec_sha256"]),
                           ("Model SHA-256", row["evidence_sha256"]),
                           ("Graph SHA-256", row["graph_sha256"]),
                           ("Result SHA-256", row["result_sha256"]), ("Tools", row["tools"])])
        fields = _fields([("Reasons", row["reasons"]), ("Limits", row["limits"]), *attempts])
        articles.append(f'<article><h3>{_text(row["id"])} · {_text(row["model"])}</h3>'
                        f'<p>{_text(row["kind"])} · <strong>{_text(row["status"])}</strong></p>'
                        f'<pre aria-label="Check specification">{_text(spec)}</pre>{fields}'
                        f'<details><summary>SHA-256 fingerprints</summary>{sources}</details></article>')
    return ('<section id="supplemental"><h2>Supplemental observations</h2>'
            '<p>These checks cover the supplied finite graph and stated limits. '
            'Use the exported run for the full history paths.</p>' + "".join(articles) + '</section>')


def render(ledger, *, gates=None, run_id=None, supplemental=None):
    """Render a trusted scout-campaign-result/1 ledger without rerunning checks."""
    if not isinstance(ledger, dict) or ledger.get("schema") != "scout-campaign-result/1":
        raise ValueError("expected a scout-campaign-result/1 ledger")
    if not isinstance(ledger.get("cells"), list) or not ledger["cells"]:
        raise ValueError("expected a nonempty list of checks")
    index = {}
    counts = Counter()
    for i, cell in enumerate(ledger["cells"], 1):
        key = cell["model"], cell["requirement"]
        if key in index:
            raise ValueError("duplicate model/requirement pair")
        if (cell["status"] not in _STATUSES or
                cell["result"]["verdict"] != cell["status"]):
            raise ValueError("unknown or inconsistent campaign verdict")
        index[key] = (i, cell)
        counts[cell["status"]] += 1
    assessments = _gate_index(gates, index)
    review = []
    review_keys = {}
    for item in ledger["review_queue"]:
        key = item["model"], item["requirement"]
        if key not in index:
            raise ValueError("unknown review queue item")
        review.append((key, item["reason"]))
        review_keys[key] = None
    for key, entry in assessments.items():
        tally = Counter(item["status"] for item in entry["gates"].values())
        if tally["fail"] or tally["unknown"]:
            review.append((key, f'Evidence gates · {tally["fail"]} failed · {tally["unknown"]} unknown'))
            review_keys[key] = None
    models = dict.fromkeys(m for m, _ in index)
    requirements = dict.fromkeys(r for _, r in index)
    stats = f'<div class="stats">{_stats(counts)}</div>'
    if assessments:
        gated = Counter(entry["status"] for entry in assessments.values())
        stats = (f'<div class="stats"><strong>Gated</strong>{_stats(gated)}</div>'
                 f'<div class="stats"><strong>Raw model</strong>{_stats(counts)}</div>'
                 '<p>All eight evidence gates must pass for a conclusive gated verdict. '
                 'Inspect raw model violations even when gates are unresolved.</p>')
    checks = "".join(_check(*index[key], assessments.get(key))
                     for key in dict.fromkeys([*review_keys, *index]))
    engines = ledger.get("engines") or {"engine": ledger.get("engine_sha256")}
    provenance = _fields([
        ("Manifest SHA-256", ledger.get("manifest_sha256")),
        ("Backend", ledger.get("backend")),
        *((f"{kind} SHA-256", digest) for kind, digest in engines.items()),
        ("Limits", ledger.get("limits")),
    ])
    title = _text(ledger["component"])
    run = f" · Run {_text(run_id)}" if run_id is not None else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Property Scout</title><style>{_STYLE}</style></head>
<body><header><div class="wrap">
<nav class="line" aria-label="Report"><b>◈ &nbsp; PROPERTY SCOUT</b>
<div><a href="#checks">Matrix</a><a href="#review">Review</a><a href="#provenance">Provenance</a></div></nav>
<p class="kicker">Requirements campaign{run}</p><h1>{title}</h1>
<p>{len(requirements)} requirement{"s" if len(requirements) != 1 else ""} &nbsp;·&nbsp;
{len(models)} model{"s" if len(models) != 1 else ""} &nbsp;·&nbsp; {len(index)} check{"s" if len(index) != 1 else ""}</p>
{stats}</div></header>
<main class="wrap">
<div class="overview">{_matrix(index, models, requirements, review_keys, assessments)}{_queue(index, review)}</div>
<p class="scope">Each verdict applies to the supplied finite graph within its bounds.
Matching results do not establish model equivalence. Trigger hits count reachable states or
transitions. Look for a replayed fair witness when fairness is assumed.</p>
<section id="evidence"><h2>Check details</h2>{checks}</section>
{_supplemental(supplemental)}
<section id="provenance"><h2>Run provenance</h2>{provenance}
<p>{_text(ledger.get("scope", "Check the harness and model assumptions before drawing conclusions about source behavior."))}</p>
<a href="#checks">Back to matrix ↑</a></section></main></body></html>
"""

_STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f6f5ef;color:#172f34;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
.wrap{width:min(1140px,92%);margin:auto}
header{background:#102f35;color:#fffefa;padding-bottom:26px}
nav{padding:17px 0;border-bottom:1px solid #ffffff30;font-size:14px}
nav b,.kicker{letter-spacing:.1em}
nav a{color:#e5f3ed;margin-right:22px}
nav a:last-child{margin:0}
.line,.stats{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1,h2,h3,h4,p,ol,dl,pre{margin:0}
h1,h2{font:normal clamp(34px,4.7vw,58px)/1.15 Georgia,serif;letter-spacing:-.025em}
h2{font-size:30px;margin-bottom:8px}
h2 span,h3 span{color:#53696c}
h3{font-size:21px}
h4{margin:18px 0 10px}
p{color:#465e61;font-size:14px;margin-top:6px}
header p{color:#cee5df;font-size:16px}
.kicker{color:#91dbc1;text-transform:uppercase;font:bold 12px monospace;margin:24px 0 8px}
.stats{margin-top:20px;justify-content:flex-start}
.stats span,.badge{display:inline-block;font-size:14px;font-weight:600;padding:6px 12px;border-radius:5px}
.stats b{margin-right:4px}
.stats strong{width:100px}
.stats + .stats{margin:10px 0 14px}
.verdict small{margin-top:4px}
.gates{display:block;margin:12px 0}
.gates div{display:grid;grid-template-columns:16rem 1fr;gap:6px 20px;padding:7px 0;border-top:1px solid #d3dbd5}
.gates dt{display:flex;justify-content:space-between;align-items:center;gap:4px;font-weight:600}
.gates b{padding:2px 8px;border-radius:4px;font-size:13px}
.sr{position:absolute;left:0;top:0;height:1px;width:1px;overflow:hidden;clip-path:inset(50%)}
.Verified,.pass{color:#12614e;background:#def1e7}
.Violated,.failure,.fail{color:#972c22;background:#fbe2d9}
.Inconclusive,.unknown{color:#794709;background:#ffedc8}
.overview,.columns{display:grid;grid-template-columns:minmax(0,2fr) minmax(270px,1fr);gap:30px}
.overview{margin:32px 0 16px}
#review{border-left:1px solid #c9d4ce;padding-left:24px}
#review h2 span{font:600 16px system-ui,sans-serif;vertical-align:middle}
ol{padding-left:22px;max-height:340px;overflow:auto}
li::marker{color:#53696c}
li a,td a{display:block;padding:6px;text-decoration:none}
li a:hover,td a:hover{text-decoration:underline;background:#edf1ec}
a,summary{color:#0b6356;text-underline-offset:3px}
small{display:block;font-size:13px;color:#4a5e61}
.scope{margin:24px 0 32px;padding:12px 18px;border-left:3px solid #498977;background:#ebefe8}
.scroll{overflow:auto;margin:14px 0;background:#fffefa;border:1px solid #d3dbd5;border-radius:7px}
table{width:100%;border-spacing:0;font-size:14px;text-align:left;font-variant-numeric:tabular-nums}
th,td{padding:10px 12px;min-width:6em;border-top:1px solid #d3dbd5}
thead th{background:#e8eeea;color:#385255;border:0}
article thead th{white-space:nowrap}
#checks th{min-width:9em}
#checks .verdict{min-width:11.5em}
#checks a{position:relative}
#checks tbody th{z-index:1}
#checks tbody th{position:sticky;left:0;background:#fffefa;max-width:14em}
#checks thead th:first-child{position:sticky;left:0}
#checks td{padding:3px 6px}
.cycle{background:#fff4e6}
.failure{display:block;font-weight:bold;padding:2px 5px}
article{margin:16px 0 24px;border:1px solid #cdd7d1;background:#fffefa;border-radius:10px;padding:24px}
:target{scroll-margin-top:16px}
article:target{border-color:#0b6356;box-shadow:inset 4px 0 #0b6356}
:focus-visible{outline:3px solid #cb730f;outline-offset:2px}
.statement{font:22px/1.4 Georgia,serif;color:#173737;margin-top:12px}
code,pre{font:14px/1.55 ui-monospace,monospace;white-space:pre-wrap}
pre{padding:12px 16px;background:#193d41;color:#e0faf1;border-radius:5px;margin:14px 0}
.columns{grid-template-columns:1fr 1fr;gap:8px 24px}
dl{display:grid;grid-template-columns:minmax(6em,9em) 1fr;font-size:14px;gap:6px}
dt{color:#506668}
dd{margin:0}
article .line:last-child{border-top:1px solid #d3dbd5;margin-top:18px;padding-top:14px;font-size:14px}
summary{cursor:pointer}
details dd,#provenance dd{font:13px/1.6 monospace}
details dl,#provenance dl{margin:12px 0}
#provenance{margin:36px 0}
#provenance a{display:inline-block;margin-top:16px}
@media(max-width:800px){
.overview,.columns{grid-template-columns:minmax(0,1fr)}
#review{padding:0;border:0}
article{padding:16px}
dl{grid-template-columns:8em 1fr}
.stats{gap:5px}
.stats strong{width:100%}
.gates div{grid-template-columns:1fr}
.stats span{font-size:13px;padding:5px}
}
@media print{
nav,article a,#provenance a{display:none}
*{print-color-adjust:exact}
.wrap{width:100%}
body,header{background:white;color:black}
header p,.kicker{color:black}
.overview{display:block}
#review{padding:0;border:0}
ol,.scroll{max-height:none;overflow:visible}
table,th,td,#checks th,.badge,small,code{min-width:0;font-size:9pt;padding:3px}
article thead th{white-space:normal}
#checks th,#checks tbody th,#checks .verdict{min-width:0;position:static}
table{table-layout:fixed}
tr,h2,h3{break-inside:avoid}
h2,h3,h4{break-after:avoid}
}
"""
