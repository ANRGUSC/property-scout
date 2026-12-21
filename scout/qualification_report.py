"""Self-contained, script-free review of the pinned scope and paired controls."""

from html import escape
import json


def _text(value):
    return escape(str(value)) if value is not None else "—"


def _badge(value):
    tone = "green" if value in ("qualified", "pass") else "amber"
    return f'<span class="{tone}">{_text(value)}</span>'


def _pair(data):
    left, right = data["baseline"], data["control"]
    difference = data.get("observed_difference")
    contrast = ""
    if difference:
        steps = ' <b>→</b> '.join(f'<code>{_text(step)}</code>' for step in difference["path"])
        rows = []
        for field, change in difference["changes"].items():
            values = "".join("<td><code>" + _text(json.dumps(change[k], sort_keys=True)) +
                             "</code></td>" for k in ("baseline", "control"))
            rows.append(f"<tr><th>{_text(field)}</th>{values}</tr>")
        contrast = f"""
        <h3>First observed difference</h3><p>{steps or 'Initial state'}</p>
        <div class="scroll"><table><thead><tr><th>Observation</th>
        <th>{_text(left['model'])}</th><th>{_text(right['model'])}</th></tr></thead>
        <tbody>{''.join(rows)}</tbody></table></div>"""
    shared = data["shared_history"]
    witness = " → ".join(shared["path"]) or "Initial state"
    if shared["status"] == "pass":
        witness = f"{witness} · {', '.join(shared['changes'])}"
    else:
        witness = shared["reason"]
    note = data["pair_review"]
    decision = (note["decision"] + " · " + note["reviewer"]) if note else "Pending"
    details = []
    for side in (left, right):
        fidelity = side["fidelity"]
        failures = [key.replace("_", " ") for key, v in side["checks"].items() if v != "pass"]
        history = (f"{fidelity['prefixes']:,} prefixes through depth {fidelity['depth']} · "
                   f"{fidelity['edges_reached']}/{fidelity['graph_edges']} edges"
                   if "prefixes" in fidelity else "No history receipt")
        details.append(f"""<div><strong>{_text(side['model'])}</strong> · Run {side['run_id']}
          <p>{_text(side['raw_status'])} · Expected {_text(side['expected'])}</p>
          <p>{history}</p><small>{_text(', '.join(failures) or 'All mechanical checks passed')}</small></div>""")
    return f"""<article><div class="row"><h2>{_text(data['requirement'])}</h2>
      <div>Mechanical checks {_badge(data['status'])}</div></div>
      <p>{_text(data['claim']['statement'])}</p><p>Bounds · {_text(left['bounds'])}</p>
      <div class="sides">{''.join(details)}</div>
      <p>Shared witness {_badge(shared['status'])} · {_text(witness)}</p>{contrast}
      <p>Independent decision · {_text(decision)}</p>
      <small>Pair digest</small> <code>{_text(data['pair_sha256'])}</code></article>"""


def render(data):
    inv = data["inventory"]
    title = _text(inv["component"])
    stats = inv["coverage"]
    labels = (("total", "In scope"), ("current", "Current evidence"),
              ("satisfied", "Reviewed matches"), ("needs_review", "Need review"))
    counts = "".join(f'<div><strong>{stats[key]}</strong><br>{name}</div>' for key, name in labels)
    pending = []
    for blocker in data["blockers"]:
        target = blocker.get("target") or blocker.get("group") or blocker["pair"].values()
        reasons = ", ".join(blocker["reasons"]).replace("_", " ")
        pending.append(f"<li><strong>{_text(' / '.join(target))}</strong><br>{_text(reasons)}</li>")
    paired = "".join(_pair(pair) for pair in data["pairs"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>{title} · Property Scout</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f5f6;color:#192f43;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:980px;margin:auto;padding:3vw}}header,article,section{{padding:clamp(16px,3vw,32px);
border-radius:16px;margin-bottom:18px;background:white;border:1px solid #d5dee4}}
header{{background:#112e44;color:white}}.row,.stats,.sides{{display:flex;align-items:center;
flex-wrap:wrap;justify-content:space-between;gap:14px}}.stats>div,.sides>div{{flex:1;min-width:132px}}
.sides>div{{background:#eff5f6;padding:16px;border-radius:10px;min-width:min(100%,300px)}}
.stats strong{{font-size:1.9rem}}h1,h2{{margin:0;line-height:1.2}}h1{{font-size:clamp(24px,4vw,42px)}}
small{{font-weight:600}}.amber,.green{{display:inline-block;font-weight:700;border-radius:6px;padding:3px 10px}}
.amber{{color:#713900;background:#ffe3a7}}.green{{color:#12543d;background:#c8f3dc}}
header p{{color:#d4e2eb}}li{{margin:12px 0}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse}}
th,td{{text-align:left;border-bottom:1px solid #d5dee4;padding:9px}}code{{font-size:14px}}
article,section,footer{{overflow-wrap:anywhere}}b{{color:#147365}}
@media print{{article,section{{break-inside:avoid}}header,header p{{color:black}}}}
</style></head><body><main><header><small>PROPERTY SCOUT &nbsp; / &nbsp; SNAPSHOT {data['version']}</small>
<div class="row"><h1>{title}</h1>{_badge(data['status'])}</div>
<p>{_text(data['scope'])}</p><div class="stats">{counts}</div></header>
{paired}<section><h2>Review queue</h2><ul>{''.join(pending)}</ul>
<p>{len(inv['excluded'])} excluded targets · {len(inv['unlisted'])} unlisted checks</p>
<p>Reference · {_text(inv['reference'])}</p></section>
<footer>Charter <code>{_text(inv['charter_sha256'])}</code><br>
Manifest <code>{_text(inv['manifest_sha256'])}</code></footer></main></body></html>"""
