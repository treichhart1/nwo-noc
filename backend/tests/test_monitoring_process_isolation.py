"""Actual spawned-process same-schema correctness; never timing acceptance."""
import os
from uuid import uuid4
import pytest
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema,DropSchema
from app.core.database import Base
from app.models.entities import Site,Device,TelemetrySample,MonitoringReceipt
from app.customer_support.models import Ticket
from app.monitoring_isolation import IsolatedCompanion
from test_monitoring_reliability import isolated

@pytest.mark.parametrize('count',[500,1000,2500])
def test_spawned_workload_preserves_customers_tickets_and_polling(isolated,monkeypatch,count):
    url=os.getenv('RF_INTEGRATION_TEST_DATABASE_URL')
    if not url:pytest.skip('Disposable PostgreSQL required')
    for k,v in {'APP_ENV':'staging','OFFLINE_MODE':'true','SYNTHETIC_MONITORING_ENABLED':'true'}.items():monkeypatch.setenv(k,v)
    engine=create_engine(url);schema='noc92_bench_'+uuid4().hex[:12]
    with engine.begin() as db:db.execute(CreateSchema(schema))
    scoped=engine.execution_options(schema_translate_map={None:schema});Base.metadata.create_all(scoped);factory=sessionmaker(scoped);c=IsolatedCompanion(count)
    try:
        with factory.begin() as db:
            sites=[Site(name='Synthetic isolation POP'+str(i)) for i in range(40)];db.add_all(sites);db.flush()
            db.add_all([Device(source='synthetic',external_id=str(i),name='Synthetic isolation',wisp_site_id=sites[i%40].id) for i in range(1000)])
        c.start(factory,None);pid=c.process.pid;assert pid!=os.getpid()
        c.begin_round(1,None);report=c.stop()
        assert report['execution_layout']=='isolated_process_same_cgroup'
        assert report['process_pid']==pid and report['resources']==report['final_resources']==c.parent_resources
        assert report['pool_checked_out_at_stop']==0 and report['errors']==[]
        assert report['fixture_http_requests']==4 and report['cycles'][0]['summary']['active_customers']==count
        assert report['cycles'][0]['canonical_tickets']==1
        assert 'synthetic-token' not in str(report) and 'password' not in report
        with factory() as db:
            assert db.scalar(select(func.count()).select_from(Ticket))==1
            assert db.scalar(select(func.count()).select_from(TelemetrySample))==0
            assert db.scalar(select(func.count()).select_from(MonitoringReceipt))==0
        assert c.stop()==report
    finally:
        c.stop()
        with engine.begin() as db:db.execute(DropSchema(schema,cascade=True))
        engine.dispose()


def test_no_unbounded_process_capacity():
    for count in [True,0,499,2501]:
        with pytest.raises(ValueError):IsolatedCompanion(count)


def test_frozen_inline_and_isolated_business_results_are_equivalent(isolated,monkeypatch):
    import subprocess,types
    from app.customer_health.models import HealthSample,HealthBinding
    url=os.getenv('RF_INTEGRATION_TEST_DATABASE_URL')
    if not url:pytest.skip('Disposable PostgreSQL required')
    for k,v in {'APP_ENV':'staging','OFFLINE_MODE':'true','SYNTHETIC_MONITORING_ENABLED':'true'}.items():monkeypatch.setenv(k,v)
    source=subprocess.check_output(['git','show','88135f12ecec598e6cd68839260a200179a91410:backend/app/monitoring_combined.py'],text=True)
    module=types.ModuleType('accepted_140b_companion');exec(compile(source,'accepted_140b_companion','exec'),module.__dict__)
    snapshots=[]
    for cls in [module.Companion,IsolatedCompanion]:
        engine=create_engine(url);schema='noc92_bench_'+uuid4().hex[:12]
        with engine.begin() as db:db.execute(CreateSchema(schema))
        scoped=engine.execution_options(schema_translate_map={None:schema});Base.metadata.create_all(scoped);factory=sessionmaker(scoped);c=cls(500)
        try:
            with factory.begin() as db:
                sites=[Site(name='Synthetic differential POP'+str(i)) for i in range(40)];db.add_all(sites);db.flush()
                db.add_all([Device(source='synthetic',external_id=str(i),name='Synthetic differential',wisp_site_id=sites[i%40].id) for i in range(1000)])
            c.start(factory,None);report=c.stop();summary=dict(report['cycles'][0]['summary']);summary.pop('at')
            with factory() as db:
                snapshots.append({'summary':summary,'bindings':list(db.execute(select(HealthBinding.service_id,HealthBinding.circuit_id,HealthBinding.inventory_digest).order_by(HealthBinding.circuit_id))),
                    'metrics':list(db.execute(select(HealthSample.circuit_id,HealthSample.metrics).order_by(HealthSample.circuit_id))),
                    'tickets':list(db.execute(select(Ticket.customer_id,Ticket.service_id)))})
        finally:
            c.stop()
            with engine.begin() as db:db.execute(DropSchema(schema,cascade=True))
            engine.dispose()
    assert snapshots[0]==snapshots[1]


@pytest.mark.parametrize('expected,actual,valid',[(1,1,True),(120,120,True),(120,1,False),(1,120,False),(0,0,False),(True,1,False),('1',1,False)])
def test_controller_identity_allows_container_pid1_but_rejects_orphans(monkeypatch,expected,actual,valid):
    from app import monitoring_isolation as isolation
    monkeypatch.setattr(isolation.os,'getppid',lambda:actual)
    assert isolation.controller_present(expected) is valid
