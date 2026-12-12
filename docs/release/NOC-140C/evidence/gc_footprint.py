import gc,time,json,statistics,resource,sys
from app import monitoring_benchmark
baseline=len(gc.get_objects())
if sys.argv[1]=='resident-api':
 from app.main import app
else:app=None
gc.collect();objects=len(gc.get_objects());pauses=[]
for _ in range(20):
 t=time.process_time();gc.collect(2);pauses.append(time.process_time()-t)
print(json.dumps({'case':sys.argv[1],'baseline_objects':baseline,'objects':objects,'gc2_cpu_seconds':pauses,'median_gc2_cpu_seconds':statistics.median(pauses),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'scope':'Controlled pure-GC diagnostic, same hardware/runtime; not durable performance acceptance'}))
