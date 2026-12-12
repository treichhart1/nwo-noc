"""UNQUALIFIED A-B-B-A whole-poller CPU control; no repository edits."""
import json,os,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
BASE=Path('/workspace/noc140c-evidence')
os.environ.update(APP_ENV='staging',OFFLINE_MODE='true',SYNTHETIC_MONITORING_ENABLED='true',RF_SCHEDULER_ENABLED='true',SECRET_KEY='offline-codec-comparison-only-not-production',ADMIN_PASSWORD='synthetic-fixture-only',DATABASE_URL=os.environ['RF_INTEGRATION_TEST_DATABASE_URL'])
os.environ['NOC_BENCHMARK_SPOOL_ROOT']=tempfile.mkdtemp(prefix='codec-control-spool-',dir=BASE)
from app.monitoring_benchmark import measure
from app.services import monitoring_projection as p,monitoring_alerts as a
from sqlalchemy import select,case,cast,Text,type_coerce,bindparam
from sqlalchemy.types import TypeDecorator
from app.models.entities import TelemetrySample as T
from immutable_projection_prototype import build,restore,Facts
original=p.decode;validator=build(p.VALIDATOR_ID)
class ReadProjection(TypeDecorator):
    impl=Text;cache_ok=True
    def process_result_value(self,value,dialect):
        if value is None:return None
        try:return validator.validate_json(value)
        except ValueError:return json.loads(value)
def decoded(row):
    v=row.verified_projection
    if type(v) is Facts:return restore(row,v)
    return original(row)
legacy=(a.PROJECTED_HISTORY,a.PROJECTED_RECEIPT_HISTORY)
valid=p.valid_expression()
query=(select(T.id,T.sampled_at,case((valid,None),else_=T.raw_data).label('raw_data'),type_coerce(case((valid,cast(T.alert_projection,Text)),else_=None),ReadProjection()).label('verified_projection')).where(T.device_id==bindparam('history_device',type_=T.device_id.type),T.sampled_at>=bindparam('history_since',type_=T.sampled_at.type)).order_by(T.sampled_at.desc(),T.id.desc()).limit(100))
candidate=(query,a._receipt_history_statement(query))
if __name__=='__main__':
    label=sys.argv[1];trial=sys.argv[2]
    if label=='candidate':
        p.decode=decoded;a.PROJECTED_HISTORY,a.PROJECTED_RECEIPT_HISTORY=candidate
    elif label!='baseline':raise ValueError(label)
    start=time.monotonic();result=measure(1000,mature_history=100)
    out={'qualification':False,'scope':'UNQUALIFIED sameCloud hardware, original1000device/40POP/8threads/pool10/2ms poller;100-sample mature analysis window,all6000new samples/receipts. Cloud3CPU/unenforced caps/overlay. Not qualification, not1000-depth combined. No source edits.','label':label,'trial':trial,'actual_elapsed':time.monotonic()-start,'result':result}
    (BASE/f'CODEC-FULL-{trial}-{label}.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({'trial':trial,'label':label,'wall':[r['elapsed_seconds'] for r in result['rounds']],'cpu':[r['resources']['cpu_seconds'] for r in result['rounds']]}),flush=True)
