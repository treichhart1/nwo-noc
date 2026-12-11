import ast,gc,json,statistics,time,subprocess,types,tracemalloc
from datetime import datetime,timedelta,timezone
from pathlib import Path
from app.services import monitoring_alerts as current
from app.services.monitoring_policy import ReliabilityPolicy
baseline='e9d121a02f1a3aea0ec414aa8fbc2662cf8d2a06'
source=subprocess.check_output(['git','show',baseline+':backend/app/services/monitoring_alerts.py'],text=True)
node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='rules')
ns={'median':statistics.median};exec(compile(ast.Module(body=[node],type_ignores=[]),'baseline_rules','exec'),ns)
at=datetime(2026,12,11,tzinfo=timezone.utc);policy=ReliabilityPolicy()
points=[{'series':'radio','at':at-timedelta(seconds=(99-i)*30),'context':'same','radio_status':'up','ethernet_status':'up','metrics':{'signal':-65,'snr':30,'noise':-100+i%7,'modulation':8-i%3,'uptime':i*30,'temperature':50,'capacity':100,'utilization':30}} for i in range(100)]
assert current.rules(points,at,policy)==ns['rules'](points,at,policy)
results=[]
for pair in range(20):
 for label in (['baseline','candidate'] if pair%2==0 else ['candidate','baseline']):
  fn=ns['rules'] if label=='baseline' else current.rules
  gc.collect();start=time.perf_counter();cpu=time.process_time()
  for _ in range(1000):fn(points,at,policy)
  results.append({'pair':pair,'implementation':label,'calls':1000,'wall_seconds':time.perf_counter()-start,'cpu_seconds':time.process_time()-cpu})
report={'scope':'Unqualified local pure-rule CPU microbenchmark; not complete polling or 15-second acceptance','baseline':baseline,'history_points':100,'preserved_raw_history':True,'rounds':results,'summary':{k:{'median_wall':statistics.median(r['wall_seconds'] for r in results if r['implementation']==k),'median_cpu':statistics.median(r['cpu_seconds'] for r in results if r['implementation']==k)} for k in ['baseline','candidate']}}
Path('docs/release/NOC-140B/evidence/HISTORY-CPU-CONTROLLED.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report['summary']))
