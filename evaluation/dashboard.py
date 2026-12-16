"""Build a single offline scorecard from the archived trials and proofs."""

import json
from pathlib import Path

base = Path(__file__).resolve().parent
data = dict(
    raw={
        p.stem: json.loads(p.read_text())
        for p in sorted((base / "scores").glob("[123]-*.json"))
    },
    lean=json.loads((base / "lean/theorems.json").read_text()),
)
html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Property Scout · Agent evaluation</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f7f8f3;color:#143942;font:16px/1.55 system-ui}header{background:#113a40;color:#fff}
main,header div{max-width:1080px;margin:auto;padding:32px 5%}header div{padding-block:44px}
small{font-size:12px;font-weight:720;letter-spacing:.11em;text-transform:uppercase;color:#087665}
header small{color:#99e2ca}h1,h2{font-family:Georgia,serif;font-weight:normal;margin:8px 0;line-height:1.16}
h1{font-size:clamp(30px,5vw,52px)}h2{font-size:30px}p{max-width:780px}
nav{display:flex;align-items:center;gap:16px;flex-wrap:wrap;margin:12px 0}select,button{color:inherit;font:inherit;max-width:100%;padding:8px 12px;border:1px solid #b1c5c3;border-radius:6px;background:white;cursor:pointer}
.row{display:grid;grid-template-columns:210px 1fr 68px;align-items:center;gap:12px;margin:14px 0}.bar{height:18px;background:#dfe7df}.bar div{height:100%;background:#047365}.row:last-child .bar div{background:#b66133}
section{border-top:1px solid #bfcfcc;margin-top:32px;padding-top:25px}.cols{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}article{background:white;padding:14px;border-top:3px solid #097464;overflow-wrap:anywhere}article h3{margin:0;font-size:16px}ol{margin:8px 0;padding-left:23px}li{font-size:14px;padding:6px}.hit{background:#fbebd9;color:#823c12;font-weight:650}
code{font:14px/1.6 monospace;overflow-wrap:anywhere}details{padding:12px 0;border-top:1px solid #cbd9d0}summary{cursor:pointer}footer{padding:25px 0;font-size:14px}
@media(max-width:700px){.cols{grid-template-columns:1fr}.row{grid-template-columns:115px 1fr 60px;font-size:14px}header div{padding-block:26px}}
</style>
<header><div><small>Property Scout &nbsp; / &nbsp; Independent agent pilot</small><h1>Does discovery help an agent?</h1><p>Both agent groups found 18 of 18 planted changes with ten checks per system. The automatic shortlist found eight. A strong agent using Stateright Frontends alone matched the assisted agents on this test.</p></div></header>
<main><small>01 &nbsp; / &nbsp; Review budget</small>
<nav><label for="budget">Checks per system</label><select id="budget"><option>1</option><option>3</option><option>5</option><option selected>10</option></select>
<select id="repo" aria-label="Repository"><option value="">All systems</option><option value="1">ESP-NOW · two-phase commit</option><option value="2">SDDE · escrow</option><option value="3">etcd · Raft</option></select></nav>
<div id="bars"></div><p>Six fresh agents, one pair per system. The assisted agents could extend generated observations and checks. Each group had the same scenario and review budget. The three equivalent rewrites triggered no alarms. The automatic driver stopped on a mismatched report in one ESP-NOW case, counted here as a miss.</p>
<section><small>02 &nbsp; / &nbsp; Inspect the evidence</small><h2>Which claim changed?</h2>
<nav><select id="variant" aria-label="Source change"></select></nav><p>Highlighted claims passed on the original and failed after the change. The list follows each agent’s chosen priority order. Change the review budget above to see which failures would be missed.</p><div class="cols" id="claims"></div></section>
<section><small>03 &nbsp; / &nbsp; SDDE theorem discovery</small><h2>33 Lean checks over arbitrary run lengths</h2>
<p>Each entry links a mined relation to the name of its kernel-checked theorem in Scout.lean. Both escrow modes use the same pinned Aeneas transition and adapted byte runtime. The 33 mode-specific results include overlapping claims.</p>
<div id="proofs"></div></section>
<footer>Development study · Three small bounded environments, one pair per repository. No measurement of reviewer acceptance, speed or token savings. No upstream defects are claimed. See the accompanying source archive for the changes, generated proofs and reproduction scripts.</footer></main>
<script>
const data=DATAHERE, $=id=>document.getElementById(id), labels={A:'Agent + Frontends',B:'Agent + Scout',auto:'Automatic shortlist'}, systems=['','ESP-NOW','SDDE','Raft'];
function el(tag,text,parent){let node=document.createElement(tag);if(text)node.textContent=text;parent.append(node);return node}
function update(){
 const keys=Object.keys(data.raw).filter(k=>k.startsWith($('repo').value)&&!k.endsWith('clean')&&!k.endsWith('equivalent'));
 const before=$('variant').value;$('variant').replaceChildren();$('bars').replaceChildren();
 keys.forEach(k=>el('option',systems[k[0]]+' · '+k.slice(2).replaceAll('-',' '),$('variant')).value=k);
 if(keys.includes(before))$('variant').value=before;
 for(const arm in labels){
 let total=keys.filter(k=>Array.isArray(data.raw[k][arm])&&data.raw[k][arm].slice(0,+$('budget').value).some(x=>x.verdict==='Violated')).length;
 let r=el('div','',$('bars'));r.className='row';el('b',labels[arm],r);let bar=el('div','',r);bar.className='bar';el('div','',bar).style.width=100*total/keys.length+'%';el('b',total+' / '+keys.length,r)
 }changes()
}
function changes(){
 let k=$('variant').value;$('claims').replaceChildren();
 for(const arm in labels){
 let a=el('article','',$('claims'));el('h3',labels[arm],a);let res=data.raw[k][arm];
 if(!Array.isArray(res)){el('p','Driver stopped before checking. A participant recorded a different decision from its report.',a);continue}
 let list=el('ol','',a);
 res.slice(0,+$('budget').value).forEach(x=>{let li=el('li',x.name,list);if(x.verdict==='Violated'){li.className='hit';li.textContent+=' · Failed'}})
 }}
for(const x of data.lean){let d=el('details','',$('proofs'));el('summary','Deadline '+x.mode+' · '+x.kind+' · '+x.formula,d);el('code',x.name,d)}
$('budget').onchange=$('repo').onchange=update;$('variant').onchange=changes;update()
</script></html>"""
(base / "Agent-Study.html").write_text(
    html.replace(
        "DATAHERE", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    )
)
