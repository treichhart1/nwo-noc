"""Differential transaction outcomes and real concurrent lock-order checks."""
import ast
from collections import defaultdict
import copy
from datetime import timedelta
import os
from pathlib import Path
import subprocess
import uuid

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.database import Base
from app.models.entities import (Device, Site, NetworkLink, TelemetrySample, MonitoringReceipt,
    MonitoringJob, MonitoringAttempt, MonitoringAlert, AuditLog)
from app.services import monitoring_alerts as alerts, monitoring_scheduler as scheduler
from test_rf_postgres_integration import postgres_db
from test_monitoring_reliability import isolated, setup, NOW

BASELINE='415125e94cba15d9d720229d99d4405f17f02c18'


def function_from_baseline(path, name, namespace):
    source = subprocess.check_output(['git','show',BASELINE+':'+path],
        cwd=Path(__file__).resolve().parents[2],text=True,timeout=10)
    fn = next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name)
    scope = dict(namespace)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'accepted_'+name,'exec'),scope)
    return scope[name]


@pytest.fixture(scope='module')
def legacy_execute():
    old_process=function_from_baseline('backend/app/services/monitoring_alerts.py','process',{**vars(alerts),'defaultdict':defaultdict})
    return function_from_baseline('backend/app/services/monitoring_scheduler.py','execute',
        {**vars(scheduler),'process':old_process})


def state(db):
    samples=list(db.scalars(select(TelemetrySample).order_by(TelemetrySample.id)))
    sample_keys={s.id:(s.device_id,s.sampled_at) for s in samples}
    rows=list(db.scalars(select(MonitoringAlert).order_by(MonitoringAlert.id)))
    alert_keys={r.id:(r.device_id,r.series,r.rule) for r in rows}
    def clean(value):
        if isinstance(value,dict):
            return {k: sample_keys.get(v,v) if k in {'sample_id','latest_sample_id'} else clean(v) for k,v in value.items()}
        if isinstance(value,list):return [clean(v) for v in value]
        return value
    def columns(row, excluded=()):
        return {c.name: clean(copy.deepcopy(getattr(row,c.name))) for c in row.__table__.columns if c.name not in excluded}
    audits=[]
    for r in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        v=columns(r,('id',))
        if r.entity_type=='monitoring_alert':v['entity_id']=alert_keys[int(r.entity_id)]
        audits.append(v)
    return {'samples':[columns(s,('id',)) for s in samples],
        'receipts':[{**columns(r,('id','sample_id')),'sample':sample_keys[r.sample_id]}
            for r in db.scalars(select(MonitoringReceipt).order_by(MonitoringReceipt.id))],
        'alerts':[columns(r,('id',)) for r in rows], 'audits':audits,
        'attempts':[columns(r,('token','duration_ms')) for r in db.scalars(select(MonitoringAttempt).order_by(MonitoringAttempt.started_at))],
        'jobs':[columns(r) for r in db.scalars(select(MonitoringJob).order_by(MonitoringJob.key))]}


@pytest.mark.parametrize('vendor',['Ubiquiti','Cambium','Racom','Aviat','MikroTik'])
@pytest.mark.parametrize('mode',['normal','weak','timeout','stale','missing','invalid'])
def test_complete_poll_transaction_matches_accepted_baseline(postgres_db,isolated,tmp_path,legacy_execute,vendor,mode):
    compare_transactions(postgres_db,tmp_path,legacy_execute,vendor,mode)


def compare_transactions(db,tmp_path,legacy_execute,vendor,mode,*,round_count=6,collector=None):
    device,job=setup(db,mode,vendor)
    if vendor in {'Racom','Aviat'}:
        a=Site(name='Synthetic A',site_type='pop');z=Site(name='Synthetic Z',site_type='pop')
        db.add_all([a,z]);db.flush()
        peer=Device(source='synthetic',external_id='peer',name='Synthetic peer',vendor=vendor,enabled=True)
        db.add(peer);db.flush()
        db.add(NetworkLink(name='Synthetic paired radio',a_device_id=device.id,z_device_id=peer.id,a_site_id=a.id,z_site_id=z.id));db.flush()
    key=job.key
    db.expunge_all()
    outcomes=[]
    for index,execute in enumerate((legacy_execute,scheduler.execute)):
        savepoint=db.begin_nested()
        try:
            for n in range(round_count):
                row=db.get(MonitoringJob,key)
                row.fixture={'mode':mode if n<3 else 'normal','latency_ms':0}
                at=NOW+timedelta(seconds=n*30+(600 if round_count==60 and n>=40 else 0))
                pair=scheduler.claim(db,'differential',now=at,limit=1)[0]
                options={} if collector is None else {'collector':lambda session,job,now:collector(session,job,now,n)}
                result=execute(db,*pair,now=at,spool_dir=tmp_path/str(index),**options)
                db.flush()
                if result.get('spool_slot'):
                    scheduler.spool.acknowledge(tmp_path/str(index),result['spool_key'],result['spool_slot'])
            outcomes.append(state(db))
        finally:
            savepoint.rollback()
            db.expunge_all()
    assert outcomes[0]==outcomes[1]


@pytest.mark.parametrize('vendor',['Ubiquiti','Cambium','Racom','Aviat','MikroTik'])
def test_sixty_rounds_preserve_uptime_context_and_gap_resets(postgres_db,isolated,tmp_path,legacy_execute,vendor):
    def collector(db,job,now,n):
        value=scheduler.collect(db,job,now).model_copy(deep=True)
        uptime=float(1000+n*30 if n<30 else (n-30)*30)
        if value.format=='mikrotik':
            value.payload['uptime_seconds']=uptime
        else:
            value.payload['measurements']['uptime_seconds']=uptime
            value.payload['unavailable'].pop('uptime_seconds',None)
            field='link.uptime_seconds' if value.format=='microwave' else 'uptime_seconds'
            value.payload['original_values'][field]=uptime
            value.payload['original_units'][field]='seconds'
            if n>=20:value.payload['mapping_digest']=('1' if n<45 else '2')*64
        return value
    compare_transactions(postgres_db,tmp_path,legacy_execute,vendor,'weak',round_count=60,collector=collector)


@pytest.mark.parametrize('recent',[False,True])
@pytest.mark.parametrize('existing',[False,True])
def test_joined_history_and_receipt_match_separate_reads(postgres_db,isolated,recent,existing):
    db=postgres_db;device,job=setup(db)
    for n in range(125 if recent else 1):
        db.add(TelemetrySample(device_id=device.id,sampled_at=NOW-timedelta(seconds=n*30) if recent else NOW-timedelta(days=2),raw_data={'synthetic':n}))
    db.flush()
    sample=db.scalar(select(TelemetrySample).where(TelemetrySample.device_id==device.id).order_by(TelemetrySample.id))
    if existing:db.add(MonitoringReceipt(job_key=job.key,slot_at=NOW,sample_id=sample.id,accepted_at=NOW,replayed=False));db.flush()
    before=list(db.execute(alerts.history_statement(device.id,NOW)))
    duplicate=db.scalar(select(MonitoringReceipt.id).where(MonitoringReceipt.job_key==job.key,MonitoringReceipt.sample_id==sample.id).limit(1))
    after,found=alerts.history_receipt_snapshot(db,device.id,job.key,sample.id,now=NOW)
    assert [(r.id,r.sampled_at,r.raw_data) for r in before]==[(r.id,r.sampled_at,r.raw_data) for r in after]
    assert found is bool(duplicate)
    assert len(after)==(100 if recent else 0)


@pytest.fixture(scope='module')
def independent_factory():
    url=os.getenv('RF_INTEGRATION_TEST_DATABASE_URL')
    if not url:pytest.skip('Disposable PostgreSQL URL required')
    engine=create_engine(url)
    with engine.connect() as db:
        if db.scalar(text('SELECT current_database()'))!='nwo_noc':pytest.fail('Disposable nwo_noc database required')
    schema='noc138a_locks_'+uuid.uuid4().hex[:12]
    with engine.begin() as db:db.execute(CreateSchema(schema))
    scoped=engine.execution_options(schema_translate_map={None:schema})
    Base.metadata.create_all(scoped)
    try:yield sessionmaker(scoped)
    finally:
        with engine.begin() as db:db.execute(DropSchema(schema,cascade=True))
        engine.dispose()


@pytest.mark.parametrize('blocked',['row','fence'])
def test_skipped_or_fenced_job_does_not_take_device_lock(independent_factory,isolated,tmp_path,blocked):
    factory=independent_factory
    with factory() as seed:
        device,job=setup(seed,'normal')
        pair=scheduler.claim(seed,'lock-order',now=NOW,limit=1)[0]
        device_id=device.id;seed.commit()
    try:
        with factory() as holder, factory() as worker, factory() as witness:
            if blocked=='row':holder.execute(select(MonitoringJob).where(MonitoringJob.key==pair[0]).with_for_update())
            result=scheduler.execute(worker,pair[0],pair[1] if blocked=='row' else 'wrong-token',now=NOW,spool_dir=tmp_path)
            assert result=={'result':'fenced','network_requests':0}
            # Worker transaction is deliberately still open. An advisory function
            # evaluated before SKIP LOCKED/fencing would make this check fail.
            assert witness.scalar(text('SELECT pg_try_advisory_xact_lock(:key)'),{'key':871000+device_id}) is True
            witness.rollback();worker.rollback();holder.rollback()
    finally:
        with factory() as cleanup:
            cleanup.delete(cleanup.get(MonitoringJob,pair[0]));cleanup.flush()
            cleanup.delete(cleanup.get(Device,device_id));cleanup.commit()


def test_templates_refetch_rows_and_bind_each_device(postgres_db,isolated):
    db=postgres_db;device,job=setup(db)
    sample=TelemetrySample(device_id=device.id,sampled_at=NOW,raw_data={'synthetic':'before'})
    db.add(sample);db.flush()
    first,found=alerts.history_receipt_snapshot(db,device.id,job.key,sample.id,now=NOW)
    assert first[0].raw_data=={'synthetic':'before'} and not found
    sample.raw_data={'synthetic':'after'};db.flush()
    second,_=alerts.history_receipt_snapshot(db,device.id,job.key,sample.id,now=NOW)
    assert second[0].raw_data=={'synthetic':'after'} and first[0].raw_data=={'synthetic':'before'}
    empty,_=alerts.history_receipt_snapshot(db,device.id+1,job.key,sample.id,now=NOW)
    assert empty==[]
    stale,_=alerts.history_receipt_snapshot(db,device.id,job.key,sample.id,now=NOW+timedelta(days=2))
    assert stale==[]


def test_concurrent_workers_keep_independent_parameters(independent_factory,isolated,tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    factory=independent_factory;barrier=Barrier(2)
    with factory() as seed:
        for i in range(2):
            device=Device(source='synthetic',external_id='parallel-'+str(i),name='Synthetic parallel',vendor='Ubiquiti',enabled=True)
            seed.add(device);seed.flush()
            scheduler.enroll(seed,{'device_id':device.id,'interval_seconds':15,'fixture':{'mode':'normal'}},now=NOW)
        pairs=scheduler.claim(seed,'parallel-differential',now=NOW,limit=2);seed.commit()
    def collect(db,job,now):
        barrier.wait(timeout=10)
        return scheduler.collect(db,job,now)
    def run(pair):
        with factory() as db:
            result=scheduler.execute(db,*pair,now=NOW,collector=collect,spool_dir=tmp_path);db.commit()
            if result.get('spool_slot'):scheduler.spool.acknowledge(tmp_path,result['spool_key'],result['spool_slot'])
            return result['result']
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(run,pairs))==['success','success']
    with factory() as db:
        rows=list(db.execute(select(MonitoringJob.device_id,TelemetrySample.device_id)
            .select_from(MonitoringReceipt).join(MonitoringJob,MonitoringJob.key==MonitoringReceipt.job_key)
            .join(TelemetrySample,TelemetrySample.id==MonitoringReceipt.sample_id)))
        assert len(rows)==2 and all(a==b for a,b in rows)


def test_large_identifier_preserves_64bit_advisory_key(postgres_db,isolated,tmp_path):
    db=postgres_db
    device=Device(id=2147000000,source='synthetic',external_id='large-id',name='Synthetic large identifier',vendor='Ubiquiti',enabled=True)
    db.add(device);db.flush()
    scheduler.enroll(db,{'device_id':device.id,'interval_seconds':15,'fixture':{'mode':'normal'}},now=NOW)
    pair=scheduler.claim(db,'large-identifier',now=NOW,limit=1)[0]
    assert scheduler.execute(db,*pair,now=NOW,spool_dir=tmp_path)['result']=='success'
