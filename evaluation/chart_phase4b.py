"""Render the measured Phase4A/4B comparison without external chart dependencies."""

import json
from pathlib import Path


def main():
    out = Path("docs/backend-release/evidence/phase4b")
    rows = json.loads((out / "before-after.json").read_text())
    data = {}
    for environment in ["local", "staging"]:
        selected = [
            r
            for r in rows
            if r["environment"] == environment
            and r["operation"] in ["new_conversation", "existing_conversation"]
        ]
        selected.sort(key=lambda r: 0 if r["operation"] == "new_conversation" else 1)
        data[environment] = selected
    html = """<!doctype html><html><head><meta charset="utf-8"><style>
:root{font-family:var(--font-sans);color:var(--foreground)}
body{margin:0}h3{font-size:17px;margin:4px 0 12px}p{line-height:1.5}button{font:inherit;border:1px solid var(--border);border-radius:var(--radius);padding:7px 12px;background:var(--secondary);color:var(--foreground);cursor:pointer}button[aria-pressed=true]{background:var(--accent);color:var(--accent-foreground);border-color:var(--ring)}.controls{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}.legend{display:flex;gap:18px;font-size:12px;margin:6px 0}.key{display:inline-block;width:10px;height:10px;margin-right:5px;border-radius:2px}.chart{height:248px;width:100%;display:block}.note{font-size:12px;color:var(--muted-foreground);margin:10px 0}table{width:100%;border-collapse:collapse;font-size:12px}td,th{text-align:left;padding:7px 4px;border-bottom:1px solid var(--border);font-variant-numeric:tabular-nums}th{font-weight:600}svg text{fill:var(--foreground);font-family:var(--font-sans)}
</style></head><body><section aria-label="Measured backend latency comparison"><h3>Backend latency and the cost of fresh authority checks</h3>
<div class="controls"><button id="local" aria-pressed="true">Local PostgreSQL</button><button id="staging" aria-pressed="false">WSL → Supabase</button></div>
<div class="legend"><span><i class="key" style="background:var(--chart-1)"></i>Accepted Phase4A</span><span><i class="key" style="background:var(--chart-2)"></i>Phase4B</span></div>
<svg class="chart" id="chart" viewBox="0 0 680 235" role="img" aria-label="Median latency before and after Phase4B"></svg>
<table><thead><tr><th>Request</th><th>Warm N per side</th><th>SQL before → after</th><th>Transactions</th></tr></thead><tbody id="rows"></tbody></table>
<p class="note">Deterministic graph responses with real persistence; model time excluded. Actual compiled-graph qualification is separate. Hosted samples are exploratory, with no production tail guarantee.</p><p class="note" id="finding"></p></section><script>
const measurements=DATA;
const svg=document.getElementById('chart');
function show(environment){
 document.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.id===environment)));
 const rows=measurements[environment],unit=environment==='local'?'ms':'s',factor=environment==='local'?1000:1;
 if(!rows.length){svg.innerHTML='<text x="10" y="40">Comparison not yet available</text>';return;}
 const maximum=Math.max(...rows.flatMap(r=>[r.before.p50_seconds,r.after.p50_seconds]))*factor*1.18;
 const left=54,right=650,top=20,bottom=183,height=bottom-top;
 let content='';
 for(let i=0;i<=4;i++){const value=maximum*i/4,y=bottom-height*i/4;content+=`<line x1="${left}" y1="${y}" x2="${right}" y2="${y}" stroke="var(--border)"/><text x="46" y="${y+4}" text-anchor="end" font-size="11">${value.toFixed(environment==='local'?0:1)}</text>`;}
 content+=`<text x="8" y="12" font-size="11">${unit}</text>`;
 rows.forEach((r,i)=>{const center=206+i*290;['before','after'].forEach((side,j)=>{const value=r[side].p50_seconds*factor,h=value/maximum*height,x=center+(j===0?-66:4),y=bottom-h;content+=`<rect x="${x}" y="${y}" width="62" height="${h}" rx="3" fill="var(--chart-${j+1})"/><text x="${x+31}" y="${y-7}" font-size="12" text-anchor="middle">${value.toFixed(environment==='local'?0:2)} ${unit}</text>`});content+=`<text x="${center}" y="208" font-size="12" text-anchor="middle">${i===0?'New conversation':'Existing conversation'}</text>`;});
 svg.innerHTML=content;
 document.getElementById('rows').innerHTML=rows.map((r,i)=>`<tr><td>${i===0?'New':'Existing'}</td><td>${r.before.warm_samples}/${r.after.warm_samples}</td><td>${r.before.mean_sql_statements} → ${r.after.mean_sql_statements}</td><td>${r.before.mean_transactions} → ${r.after.mean_transactions}</td></tr>`).join('');
 document.getElementById('finding').textContent=environment==='local'?'Final persistence uses fewer transactions and fresh fencing adds SQL. Timings vary between runs; local fixtures remain sub-second.':'The 2–4 second model-inclusive objective remains unmet. Extra authority checks increase SQL cost on this measured path.';
}
for(const button of document.querySelectorAll('button'))button.onclick=()=>show(button.id);
show('local');
</script></body></html>""".replace("DATA", json.dumps(data))
    (out / "performance-overview.html").write_text(html)
    print("Performance chart generated from before-after.json")


if __name__ == "__main__":
    main()
