"""Policy/configuration rejections are not reachability observations."""
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select, func
from app.models.entities import Device, MonitorCheck, MonitorEvent
from app.integrations.read_only import IntegrationFailure
from app.services import monitoring
from test_rf_postgres_integration import postgres_db


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(monitoring.settings, 'offline_mode', True)
    monkeypatch.setattr(monitoring.settings, 'synthetic_monitoring_enabled', False)
    monkeypatch.setattr(monitoring.settings, 'rf_scheduler_spool_dir', str(tmp_path))
    monkeypatch.setattr(monitoring.socket, 'create_connection', lambda *a, **k: pytest.fail('unauthorized socket'))


def device(db, **values):
    d = Device(source='operator-native', external_id='policy-state-fixture', name='Synthetic policy fixture',
               enabled=True, monitor_enabled=True, ip_address='192.0.2.142', monitor_status='up',
               monitor_last_checked_at=datetime.now(timezone.utc)-timedelta(minutes=5),
               monitor_consecutive_failures=1, **values)
    db.add(d); db.commit()
    return d


def unchanged(db, d, original):
    db.expire_all(); d=db.get(Device,d.id)
    assert (d.monitor_status, d.monitor_consecutive_failures, d.monitor_last_checked_at) == original
    assert db.scalar(select(func.count()).select_from(MonitorCheck).where(MonitorCheck.device_id==d.id)) == 0
    assert db.scalar(select(func.count()).select_from(MonitorEvent).where(MonitorEvent.device_id==d.id)) == 0


def test_manual_offline_rejection_never_creates_false_outage(postgres_db, isolated):
    db=postgres_db;d=device(db)
    original=(d.monitor_status,d.monitor_consecutive_failures,d.monitor_last_checked_at)
    for _ in range(2):
        with pytest.raises(IntegrationFailure, match='disabled'):
            monitoring.check_device(db,d,force=True)
    unchanged(db,d,original)


def test_default_worker_suppresses_unmeasured_targets(postgres_db, isolated):
    db=postgres_db;d=device(db)
    original=(d.monitor_status,d.monitor_consecutive_failures,d.monitor_last_checked_at)
    for _ in range(2):
        result=monitoring.run_due_checks(db)
        assert result['enabled']==1 and result['checked']==0 and result['policy_or_configuration_suppressed']==1
    unchanged(db,d,original)


def test_missing_configuration_is_not_network_failure(postgres_db, isolated, monkeypatch):
    db=postgres_db;d=device(db);d.ip_address=None;db.commit()
    monkeypatch.setattr(monitoring.settings,'offline_mode',False)
    original=(d.monitor_status,d.monitor_consecutive_failures,d.monitor_last_checked_at)
    with pytest.raises(IntegrationFailure, match='configuration_invalid'):
        monitoring.check_device(db,d,force=True)
    unchanged(db,d,original)


def test_actual_api_explains_rejection_without_mutation(postgres_db, isolated):
    from fastapi import HTTPException
    from app.api.routes import run_monitor_check
    db=postgres_db;d=device(db)
    original=(d.monitor_status,d.monitor_consecutive_failures,d.monitor_last_checked_at)
    with pytest.raises(HTTPException) as error:run_monitor_check(d.id,db=db,_=None)
    assert error.value.status_code==409 and 'no network observation' in error.value.detail
    unchanged(db,d,original)


@pytest.mark.parametrize('host,port,synthetic,allowed',[
    ('redis',6379,False,True),('redis',443,False,False),('192.0.2.142',443,True,False),
    ('198.18.0.1',443,True,True),('198.18.0.1',443,False,False),('invalid',443,True,False),
])
def test_original_offline_destination_boundary(isolated,monkeypatch,host,port,synthetic,allowed):
    monkeypatch.setattr(monitoring.settings,'synthetic_monitoring_enabled',synthetic)
    assert monitoring._offline_target_allowed(host,port) is allowed
