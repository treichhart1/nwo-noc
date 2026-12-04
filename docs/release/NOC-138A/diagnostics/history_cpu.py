import json,time,cProfile,pstats,sys
from types import SimpleNamespace
from datetime import datetime,timedelta,timezone
from app.services.monitoring_collectors import synthetic
from app.services.monitoring_alerts import vectors

rows=[]
for index,vendor in enumerate(['Ubiquiti','Cambium','Racom','Aviat','MikroTik']):
    device=SimpleNamespace(id=index+1,vendor=vendor,source='synthetic')
    class FixtureDB:
        def get(self,*args):return device
        def scalar(self,*args):return SimpleNamespace(id=index+1)
    for n in range(60):
        env=synthetic(FixtureDB(),SimpleNamespace(device_id=device.id,fixture={'mode':'normal','latency_ms':0}),datetime(2026,12,1,tzinfo=timezone.utc)+timedelta(seconds=n*30))
        key={'radio':'rf_radio_v2','microwave':'rf_microwave_v1','mikrotik':'mikrotik_v1'}[env.format]
        raw={key:env.payload}
        if env.link_id:raw['microwave_link_id']=env.link_id
        rows.append((index*60+n+1,env.sampled_at,json.dumps(raw)))

def uncached():
    for _ in range(100):
        for sample_id,at,raw in rows:
            vectors(SimpleNamespace(id=sample_id,sampled_at=at,raw_data=json.loads(raw)))

profiler=cProfile.Profile();started=time.process_time();out=[]
if '--no-profile' in sys.argv:
    uncached()
else:
    profiler.runcall(uncached)
    stats=pstats.Stats(profiler)
    for (file,line,fn),(primitive,calls,self_cpu,cumulative,callers) in sorted(stats.stats.items(),key=lambda x:x[1][2],reverse=True)[:30]:
        out.append({'function':file.rsplit('/',1)[-1]+':'+str(line)+':'+fn,'calls':calls,'self_seconds':self_cpu,'cumulative_seconds':cumulative})
print(json.dumps({'scope':'Single-thread diagnostic only, not scheduler or durable acceptance;300synthetic values repeatedly normalized','profiling': '--no-profile' not in sys.argv,'normalizations':30000,'cpu_seconds':time.process_time()-started,'functions':out},indent=2))
