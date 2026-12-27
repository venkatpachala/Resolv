"""Build parameter-free Phase4A performance evidence from completed benchmark JSON."""
from pathlib import Path
import csv,json,statistics,math,collections,subprocess,datetime,html
O=Path('docs/backend-release/evidence/phase4a')
D=Path('docs/backend-release')


def load(path):return json.loads(path.read_text())

def write(path,data):path.write_text(json.dumps(data,indent=2)+'\n')

def csvfile(path,rows):
 if not rows:return
 with path.open('w',newline='')as f:
  w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v)if isinstance(v,(list,dict))else v for k,v in r.items()})


def main():
 O.mkdir(exist_ok=True);runs={};inventory=[]
 for p in sorted(O.glob('*/benchmark.json')):
  r=load(p);failed=any(x.get('status')=='FAIL'for x in r.get('samples',[]));status='FAIL'if failed else r.get('status','INCOMPLETE')
  inventory.append({'label':p.parent.name,'status':status,'requests':len(r.get('samples',[])),'code_mode':r.get('runtime_code_mode','initial working-tree baseline'if p.parent.name.startswith('baseline')else'working-tree'),'actual_graph':r.get('actual_compiled_graph',False),'path':str(p)})
  if status=='PASS':runs[p.parent.name]=r
 write(O/'benchmark-run-inventory.json',inventory)
 rows=[];stages=[];queries=[];concurrency=[]
 for label,r in runs.items():
  for op,v in r.get('summary',{}).items():
   ss=[x for x in r['samples']if x['operation']==op and x['phase']=='warm'];n=len(ss)
   row={'run':label,'target':r['target'],'application_mode':r.get('application_mode','development'if r['target']=='sqlite'else'production'),'operation':op,**v,'mean_commits':statistics.mean(x['commits']for x in ss),'mean_dbapi_rollback_calls':statistics.mean(x['rollbacks']for x in ss),'mean_active_transaction_rollbacks':statistics.mean(x.get('transaction_rollbacks',x['transactions']-x['commits'])for x in ss),'mean_process_cpu_seconds':statistics.mean(x['process_cpu_seconds']for x in ss),'max_rss_kib':max(x['rss_max_kib']for x in ss),'mean_orm_rows':statistics.mean(x['orm_rows']for x in ss),'mean_connection_held_seconds':statistics.mean(x['connection_held_seconds']for x in ss),'p95_qualification':'descriptive order statistic only; small N'}
   for name in ['db.execute','db.commit','db.rollback','pool.acquire','orm.materialize','http.serialize','http.json_render']:
    row[name+'_mean_exclusive_seconds']=statistics.mean(x['stages'].get(name,{}).get('exclusive_seconds',0.)for x in ss)
   row['mean_non_driver_residual_seconds']=max(0.,row['mean_seconds']-sum(row[k+'_mean_exclusive_seconds']for k in ['db.execute','db.commit','db.rollback','pool.acquire']))
   row['interaction_proxy_without_ping_or_implicit_begin']=row['mean_sql_statements']+row['mean_commits']+row['mean_active_transaction_rollbacks']
   rows.append(row)
  for sample in r['samples']:
   for name,v in sample['stages'].items():stages.append({'run':label,'operation':sample['operation'],'phase':sample['phase'],'index':sample['index'],'stage':name,**v})
  q={}
  for sample in r['samples']:
   for key,v in sample['queries'].items():
    x=q.setdefault(key,{'fingerprint':v['fingerprint'],'durations':[],'callers':collections.Counter(),'failures':0});x['durations']+=v['durations'];x['callers'].update(v['callers']);x['failures']+=v['failures']
  for key,v in q.items():
   sql=v['fingerprint'].lower()
   if 'set_config'in sql:purpose='transaction-local security context';decision='RETAIN: reduce redundant transactions, never remove RLS GUC binding'
   elif 'security_sessions'in sql or 'auth_locks'in sql or 'owner_accounts'in sql:purpose='persisted authentication or account state';decision='Consolidated internal reads; GET/HEAD snapshots only; fresh sensitive writes'
   elif 'knowledge_'in sql:purpose='authorized active knowledge';decision='Active join retained; existence query only needed on empty results'
   elif 'operator_cases'in sql or 'workflow_runs'in sql:purpose='inbox/workflow ownership state';decision='Batch bounded page associations; do not cache mutable write authority'
   elif 'rate_limit_buckets'in sql:purpose='shared rate limit';decision='RETAIN atomic limits; cold window insertion changes counts'
   elif 'execution_leases'in sql:purpose='durable admission/ownership checkpoint';decision='RETAIN; fencing/cancellation redesign deferred'
   elif 'messages'in sql:purpose='durable messages or bounded history';decision='History and persistence retained; bounded latest inbox association batched'
   else:purpose='application persistence/metadata';decision='Inspect source; no blanket removal authorized'
   queries.append({'run':label,'fingerprint_id':key,'fingerprint':v['fingerprint'],'executions':len(v['durations']),'total_seconds':sum(v['durations']),'median_seconds':statistics.median(v['durations']),'max_seconds':max(v['durations']),'calling_locations':dict(v['callers']),'purpose':purpose,'review':decision,'failed_executions':v['failures']})
  for c in r.get('concurrency',[]):
   times=sorted(x['wall_seconds']for x in c['samples']);concurrency.append({'run':label,'target':r['target'],'concurrency':c['concurrency'],'requests':c['requests'],'wall_seconds':c['wall_seconds'],'successful_requests_per_second':c['successful_requests_per_second'],'errors':c['errors'],'error_rate':c['errors']/c['requests'],'p50_seconds':statistics.median(times),'p95_seconds':times[math.ceil(.95*len(times))-1],'max_seconds':max(times),'mean_sql_per_success':statistics.mean(x['statements']for x in c['samples']if x['status']=='PASS'),'mean_transactions_per_success':statistics.mean(x['transactions']for x in c['samples']if x['status']=='PASS'),'peak_pool_occupancy':max(x['peak_pool_occupancy']for x in c['samples']),'scope':'bounded independent-conversation ASGI requests, not production capacity; process CPU under concurrency not per-request CPU'})
 write(O/'request-metrics.json',rows);csvfile(O/'request-metrics.csv',rows);csvfile(O/'stage-metrics.csv',stages);write(O/'query-patterns-ranked.json',sorted(queries,key=lambda x:-x['total_seconds']));csvfile(O/'query-patterns-ranked.csv',sorted(queries,key=lambda x:-x['total_seconds']));csvfile(O/'concurrency-metrics.csv',concurrency)
 comparisons=[]
 for target,before,after in [('sqlite','canonical-before-sqlite','canonical-after-sqlite'),('local','canonical-before-local','canonical-after-local'),('staging','baseline-staging','optimized-staging'),('staging-primary','canonical-before-staging-primary','canonical-after-staging-primary'),('staging-final','baseline-staging','final-allowlist-staging')]:
  if before not in runs or after not in runs:continue
  for op in runs[before]['summary'].keys()&runs[after]['summary'].keys():
   a=runs[before]['summary'][op];b=runs[after]['summary'][op];comparisons.append({'target':target,'operation':op,'before_run':before,'after_run':after,'before_warm_n':a['warm_samples'],'after_warm_n':b['warm_samples'],'before_p50_seconds':a['p50_seconds'],'after_p50_seconds':b['p50_seconds'],'p50_reduction_percent':100*(a['p50_seconds']-b['p50_seconds'])/a['p50_seconds'],'before_sql':a['mean_sql_statements'],'after_sql':b['mean_sql_statements'],'before_transactions':a['mean_transactions'],'after_transactions':b['mean_transactions'],'before_checkouts':a['mean_checkouts'],'after_checkouts':b['mean_checkouts'],'latency_inference':'small exploratory samples, time-separated runs and network variability; no causal share assigned to networking'})
 write(O/'before-after.json',comparisons);csvfile(O/'before-after.csv',comparisons)
 # Standard-library SVG artifacts avoid modifying the accepted dependency lock.
 for target in ['sqlite','local','staging']:
  rr=[r for r in comparisons if r['target']==target and r['operation']in ['new_conversation','existing_conversation','authentication','dashboard','inbox']]
  if not rr:continue
  width=860;height=90+len(rr)*70;maximum=max(r['before_p50_seconds']for r in rr)*1.1
  pieces=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" font-size="13" fill="#182638"><text x="15" y="25">{target}: backend-only P50 seconds — deterministic graph; small sample</text><text x="220" y="48" fill="#8c99a8">Before</text><text x="320" y="48" fill="#287b65">After</text>']
  for i,r in enumerate(rr):
   y=75+i*70;pieces.append(f'<text x="15" y="{y+15}">{html.escape(r["operation"])}</text>')
   for j,(key,color)in enumerate([('before_p50_seconds','#8c99a8'),('after_p50_seconds','#287b65')]):
    w=500*r[key]/maximum;yy=y+j*23;pieces.append(f'<rect x="220" y="{yy}" width="{w:.2f}" height="18" fill="{color}"/><text x="{230+w:.2f}" y="{yy+14}">{r[key]:.3f}s</text>')
  pieces.append('</g></svg>');(O/f'latency-{target}.svg').write_text(''.join(pieces))
 payload=json.dumps(comparisons)
 page='''<!doctype html><html><head><meta charset="utf-8"><style>body{margin:0;color:var(--foreground);font-family:var(--font-sans)}select{font:inherit;padding:5px}svg{width:100%;height:360px}p{font-size:13px;color:var(--muted-foreground)}</style></head><body><label>Environment <select id="target"><option value="staging-final">Supabase final verification (1 warm sample)</option><option value="staging-primary">Supabase repeated chat (2 warm samples)</option><option value="staging">Supabase all-workload pilot (1 warm sample)</option><option value="local">Local PostgreSQL</option><option value="sqlite">SQLite development</option></select></label><div id="plot"></div><p>Backend-only, deterministic graph responses and real persistence. Before/after use matching application mode. Small samples: these do not establish production tail latency. Repeated-chat and final-verification runs are separate; remote timings varied. The actual compiled-graph policy probe remains blocked. Financial/provider execution remains disabled.</p><script>const data=DATA;function draw(){const target=document.getElementById('target').value;const rows=data.filter(x=>x.target===target&&['new_conversation','existing_conversation','authentication','dashboard','inbox'].includes(x.operation));const max=Math.max(...rows.map(x=>x.before_p50_seconds))*1.12;let s='<svg viewBox="0 0 720 360" role="img" aria-label="Measured latency comparison">';rows.forEach((r,i)=>{const y=20+i*65;s+='<text x="0" y="'+(y+15)+'" fill="var(--foreground)" font-size="12">'+r.operation+'</text>';[['before_p50_seconds','var(--chart-1)'],['after_p50_seconds','var(--chart-2)']].forEach(([k,c],j)=>{const w=410*r[k]/max;s+='<rect x="190" y="'+(y+j*22)+'" width="'+w+'" height="17" fill="'+c+'"/><text x="'+(200+w)+'" y="'+(y+j*22+13)+'" font-size="12" fill="var(--foreground)">'+r[k].toFixed(3)+'s</text>'})});s+='<text x="190" y="350" font-size="12" fill="var(--foreground)">Upper bar: before · Lower bar: after</text></svg>';document.getElementById('plot').innerHTML=s}document.getElementById('target').onchange=draw;draw();</script></body></html>'''.replace('DATA',payload)
 (O/'performance-overview.html').write_text(page)
 print('Summarized',len(runs),'completed runs;',len(comparisons),'before/after workload comparisons;',len(concurrency),'bounded concurrency batches. Failed/incomplete runs retained separately.')


if __name__=='__main__':main()
