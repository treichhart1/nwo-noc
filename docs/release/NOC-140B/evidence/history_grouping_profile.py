import json,gc,time,statistics
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from app.services import monitoring_alerts as current
from tests.test_monitoring_grouping_equivalence import accepted_group
rows=[SimpleNamespace(points=[{'series':s,'at':datetime(2026,12,11,tzinfo=timezone.utc)-timedelta(seconds=i*30),'source_id':i} for s in ['radio','microwave']]) for i in range(100)]
original=current.read_vectors;current.read_vectors=lambda db,row:row.points
results=[]
try:
 for pair in range(20):
  for label in (['baseline','candidate'] if pair%2==0 else ['candidate','baseline']):
   gc.collect();start=time.perf_counter();cpu=time.process_time()
   fn=accepted_group if label=='baseline' else current.group_history
   for _ in range(1000):fn(None,rows)
   results.append({'pair':pair,'implementation':label,'calls':1000,'wall_seconds':time.perf_counter()-start,'cpu_seconds':time.process_time()-cpu})
finally:current.read_vectors=original
summary={k:{'median_cpu':statistics.median(r['cpu_seconds'] for r in results if r['implementation']==k),'median_wall':statistics.median(r['wall_seconds'] for r in results if r['implementation']==k)} for k in ['baseline','candidate']}
Path('docs/release/NOC-140B/evidence/GROUPING-CPU-CONTROLLED.json').write_text(json.dumps({'scope':'Unqualified pure grouping microbenchmark, exact original grouping oracle; 100 samples with two series; no polling or storage acceptance','rounds':results,'summary':summary},indent=2)+'\n');print(summary)
