"""Produce a self-contained chart from checked container timing records."""
import argparse
import json
from pathlib import Path

from .real import adjudicate, confirm, timing


def curves(result, review):
    """Translate pass and commit events to charged CPU and cumulative counts."""
    out = {}
    for arm in timing.PAIR:
        _, events = timing.replay(arm, result["windows"][arm])
        reserve = result["arms"][arm]["review_cpu"] if review else 0
        observed, completed, extra = set(), 0, 0
        points = [[0, 0, 0]]
        for stamp, label in events:
            if isinstance(label, list):
                completed += len(label) * 5
            elif label in observed:
                extra += 1
            else:
                observed.add(label)
                continue
            points.append([stamp + reserve, completed, extra])
        out[arm] = points
    key = "equal_cpu_with_review" if review else "equal_cpu"
    out["limit"] = result[key]["cpu_budget"]
    for arm in timing.PAIR:
        row = result[key]["arms"][arm]
        point = next(p for p in reversed(out[arm]) if p[0] <= out["limit"])
        adjudicate.check("chart endpoint", point[1:], [row["validated"], row["duplicated"]])
    return out


def render(report):
    confirm.audit(report)
    data = [[curves(r, True), curves(r, False)] for r in report["rounds"]]
    summary = report["matched_cpu"]["equal_cpu_with_review"]
    rows = []
    for i, r in enumerate(report["rounds"], 1):
        cells = [str(i)]
        for field in ("equal_cpu", "equal_cpu_with_review"):
            m = r[field]
            cells += [f'{m["arms"]["batch"]["validated"]} / {m["arms"]["project"]["validated"]}',
                      f'{m["effect"]["coverage_gain"]:+.1%}']
        cells.append(f'{m["effect"]["duplicate_reduction"]:.1%}')
        rows.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    return (PAGE.replace("@rows", "".join(rows))
            .replace("@gain", f'{summary["coverage_gain"]["median"]:+.1%}')
            .replace("@saved", f'{summary["duplicate_reduction"]["median"]:.1%}')
            .replace("@data", json.dumps(data, allow_nan=False, separators=(",", ":"))))


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Property Scout · What survives interruption?</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;background:#f4f5f0;color:#162945;margin:0}
main{max-width:1000px;margin:auto;padding:38px 4vw}header{display:flex;justify-content:space-between;
border-bottom:2px solid;padding-bottom:12px;font-weight:700;letter-spacing:.1em;font-size:13px}
h1{font:normal clamp(36px,5vw,62px)/1.08 Georgia,serif;letter-spacing:-.035em;margin:40px 0 15px}
h2{font-size:21px;margin-top:34px}p{max-width:76ch}strong{color:#075e53}
section{background:white;padding:22px;border:1px solid #ccd4d4;border-radius:12px;margin-top:26px}
.controls,output{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
select{padding:7px;border-radius:5px;color:inherit;font:inherit;background:white}
svg,input[type=range]{width:100%;accent-color:#075e53}svg{margin-top:16px}
output{font-weight:bold;font-variant-numeric:tabular-nums}#prior{color:#984907}#now{color:#075e53}
table{border-collapse:collapse;white-space:nowrap;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:12px 9px;border-bottom:1px solid #bac7ca}
th{font-size:14px}td:first-child,th:first-child{text-align:left}.scroll{overflow:auto}
small{display:block;margin-top:12px;color:#40516a}a{color:#075e53}
@media print{section,table{break-inside:avoid}main{padding:10px}}
</style>
<main><header><span>PROPERTY SCOUT</span><span>2.0.0rc2 &nbsp; / &nbsp; BENCHMARK</span></header>
<h1>What survives interruption?</h1>
<p>Across three paired runs at equal CPU cost including review, checkpointing each model
delivered a median <strong>@gain change in validated coverage</strong> and
<strong>@saved less duplicated work</strong> versus the previous nine-model transactions.
The targets were +30% and 50% less duplication.</p>
<section>
<div class="controls"><label>Trial <select id="round"><option value="0">1</option>
<option value="1">2</option><option value="2">3</option></select></label>
<label><input type="checkbox" id="review" checked> Include full review cost</label></div>
<svg viewBox="0 0 760 314" aria-label="Validated decisions by charged CPU seconds. Solid green for the batch and dashed brown for previous project runs." role="img" id="plot"></svg>
<label for="budget">Shared CPU budget in seconds</label>
<input type="range" id="budget" min="0" max="1000" value="1000">
<output aria-live="polite"><span id="clock"></span><span id="now"></span><span id="prior"></span></output>
<small>Move the slider to compare earlier cutoffs. Credit starts at commit. Each arm pays its own
full review cost up front when selected. The right edge is the smaller total cost of the two runs.</small>
</section>
<h2>All three final trials</h2>
<div class="scroll"><table><thead><tr><th>Trial</th><th>Worker CPU</th><th>Gain</th>
<th>With review</th><th>Gain</th><th>Duplicates saved¹</th></tr></thead><tbody>@rows</tbody></table></div>
<small>Each pair shows batch / previous validated decisions out of 900.
¹ Reduction in duplicate passes at equal CPU including review. All workers started with empty Python bytecode caches.</small>
<h2>What the controls tell us</h2>
<p>At 360 checker passes each, the batch retained 880 decisions with 8 duplicate passes.
The previous runner retained 585 with 112 duplicates. Adding external per-model checkpoints
to that runner tied the batch. Both uninterrupted workflows scored 900. A required repeat
check is counted only once per phase.</p>
<p>Three teaching implementations use real Python, C++ and Rust containers. The oracle
checked 140,580 input histories. The 900 cells share 300 policy, capacity and claim combinations.
The result depends on the interruption schedule. It cannot establish a general productivity
gain or a human approval. The <a href="https://github.com/ANRGUSC/property-scout/tree/v2/release-campaign/evaluation/real">study records</a>
include earlier trials that missed the targets.</p></main>
<script>
const runs=@data;
const get=id=>document.getElementById(id);
function draw(){
 const d=runs[+get("round").value][get("review").checked?0:1], t=d.limit*get("budget").value/1000;
 const x=s=>55+686*s/d.limit,y=n=>260-n*230/900;
 let html="";
 for(let n=0;n<=900;n+=180)html+='<path stroke="#dbe1e1" d="M55 '+y(n)+'H741"/><text x="45" text-anchor="end" y="'+(y(n)+5)+'">'+n+'</text>';
 for(let i=0;i<=5;i++)html+='<text text-anchor="middle" y="289" x="'+x(d.limit*i/5)+'">'+(d.limit*i/5).toFixed(1)+'</text>';
 html+='<text x="55" y="17">Validated decisions</text>';
 for(const [arm,id,label,color] of [["batch","now","Batch","#075e53"],["project","prior","Previous","#984907"]]){
 let path="M55 260", value=0, extra=0;
 for(const [s,n,k] of d[arm]){
 if(s>d.limit)break;
 path+="H"+x(s)+"V"+y(n);
 if(s<=t){value=n;extra=k}
 }
 html+='<path fill="none" stroke-width="3" stroke="'+color+'" stroke-dasharray="'+(arm==="batch"?"none":"7 4")+'" d="'+path+'H741"/>';
 html+='<circle fill="'+color+'" r="5" cx="'+x(t)+'" cy="'+y(value)+'"/>';
 get(id).textContent=label+" · "+value+" cells · "+extra+" duplicates";
 }
 get("clock").textContent=t.toFixed(2)+" s";
 get("plot").innerHTML=html+'<path stroke="#14293c" d="M'+x(t)+' 26V260"/>';
}
for(const id of ["budget","review","round"])get(id).addEventListener("input",draw);
draw();
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    with args.file.open("x", encoding="utf-8") as output:
        output.write(render(adjudicate.read(timing.RESULTS / "confirmation.json")))
