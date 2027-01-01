"""Shared-schema companion correctness; not full monitoring timing acceptance."""
import os
from uuid import uuid4
import pytest
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema,DropSchema
from app.core.config import settings
from app.core.database import Base
from app.models.entities import Device,Site,TelemetrySample,MonitoringReceipt
from app.monitoring_combined import Companion
from app.customer_health.models import HealthSample
from test_monitoring_reliability import isolated


@pytest.mark.parametrize('count,devices',[(500,1000),(1000,1000),(2500,1000),(1000,500)])
def test_shared_schema_bounded_health_support_and_bulk_poll(isolated,count,devices):
    url=os.getenv('RF_INTEGRATION_TEST_DATABASE_URL')
    if not url:pytest.skip('Disposable PostgreSQL URL required')
    engine=create_engine(url)
    with engine.connect() as c:
        if c.exec_driver_sql('SELECT current_database()').scalar_one()!='nwo_noc':pytest.fail('Disposable nwo_noc required')
    schema='noc92_bench_'+uuid4().hex[:12]
    with engine.begin() as db:db.execute(CreateSchema(schema))
    scoped=engine.execution_options(schema_translate_map={None:schema});factory=sessionmaker(scoped)
    Base.metadata.create_all(scoped);companion=Companion(count)
    try:
        with factory.begin() as db:
            sites=[Site(name='Synthetic combined POP'+str(i)) for i in range(40)];db.add_all(sites);db.flush()
            db.add_all([Device(source='synthetic',external_id=str(i),name='Synthetic fixture',wisp_site_id=sites[i%40].id) for i in range(devices)])
        companion.start(factory,None)
        companion.next_authentication=0 # exercise normal login renewal, never extend token TTL
        companion.cycle()
        report=companion.stop()
        assert report['successful_authentications']==2 and report['dashboard_http_concurrency']==1
        assert report['fixture_http_requests']==4 and len(report['cycles'])==2
        assert all(r['canonical_tickets']==1 and r['summary']['active_services']==count and r['summary']['counts_reconciled'] for r in report['cycles'])
        with factory() as db:
            assert db.scalar(select(func.count()).select_from(HealthSample))==count
            assert db.scalar(select(func.count()).select_from(TelemetrySample))==0
            assert db.scalar(select(func.count()).select_from(MonitoringReceipt))==0
            assert db.scalar(select(func.count()).select_from(Device))==devices
        assert 'synthetic-token' not in str(report) and 'circuit-1' not in str(report)
    finally:
        companion.stop()
        with engine.begin() as db:db.execute(DropSchema(schema,cascade=True))
        engine.dispose()


def test_no_nonisolated_or_unbounded_companion(monkeypatch):
    for count in [0,1,10000,True]:
        with pytest.raises(ValueError):Companion(count)
    monkeypatch.setattr(settings,'offline_mode',False)
    with pytest.raises(ValueError,match='Isolated'):Companion(500).start(None,None)
