"""Readiness documentation never establishes live acceptance."""
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from app.api.deps import current_user
from app.core.database import get_db
from app.main import app
from app.services.integration_readiness import catalog, readiness
from app.integrations.radio_snmp import CAPABILITIES
from app.services.microwave_model import CarrierMetrics, LinkMetrics, ENUMS
from app.notifications.models import NotificationCredential
from app.notifications.sms_models import SMSProviderConfig
from test_rf_postgres_integration import postgres_db


def test_catalog_contracts_are_not_certification():
    data = catalog(); rows = {r['id']: r for r in data['integrations']}
    assert len(rows) == 22 and {'standard-snmp','ups-mib','icmp-reachability','pushover'} <= set(rows) and data['production_decision'] == 'NO-GO'
    assert rows['airmax']['supported_metrics'] == sorted(CAPABILITIES['airmax-ac-mib-v1'])
    assert rows['cambium']['supported_metrics'] == sorted(CAPABILITIES['epmp-4600-mib-v1'])
    for r in rows.values():
        assert r['classification'] in {'BLOCKED','OPERATOR ACTION REQUIRED'}
        assert r['last_verified_connection'] is None and r['live_acceptance'] == 'NOT TESTED'
        assert not r['activation_authorized_by_this_view'] and r['credentials_stored'] is None
        assert Path(r['implementation']).is_file()
        assert all(Path('tests', p).is_file() for p in r['software_evidence'])
        assert all(u.startswith('https://') for u in r['official_references'])
    assert all(rows[k]['classification'] == 'BLOCKED' for k in ['wave','af11','mikrotik-cellular'])
    assert 'BGP' in str(rows['mikrotik-native']['missing_capabilities'])


def test_bounded_projections_never_decrypt_or_write():
    db=Mock(); db.scalars.return_value=['sms.native.twilio']; db.scalar.return_value=None
    db.execute.side_effect=[[],[SimpleNamespace(name='twilio',last_submission_at=None,last_callback_at=None)],[],Mock(first=lambda:None)]
    row=next(r for r in readiness(db)['integrations'] if r['id']=='twilio')
    assert row['credentials_stored'] and row['configuration_status']=='declared_unverified'
    assert row['last_verified_connection'] is None and row['live_acceptance']=='NOT TESTED'
    assert 'synthetic' in row['activity_scope']
    for call in db.execute.call_args_list+db.scalars.call_args_list+db.scalar.call_args_list:
        sql=str(call.args[0]); assert 'WHERE' in sql
        assert all(w not in sql for w in ['ciphertext','.config','authorization_reference','last_error'])
    for op in ['add','delete','commit','flush','rollback']:getattr(db,op).assert_not_called()


def test_authentication_and_technician_documentation_only():
    app.dependency_overrides.clear()
    assert TestClient(app).get('/api/integrations/readiness').status_code==401
    db=Mock(); app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[current_user]=lambda:SimpleNamespace(role='technician')
    try:
        response=TestClient(app).get('/api/integrations/readiness')
        assert response.status_code==200
        assert all(r['configuration_status']=='administrator_review_required' for r in response.json()['integrations'])
        assert not db.mock_calls
    finally:app.dependency_overrides.clear()


@pytest.mark.parametrize('module',['app.customer_status.public_app','app.signup.public_app','app.notifications.sms_gateway','app.notifications.slack_gateway','app.notifications.email_gateway'])
def test_public_isolation(module):
    assert TestClient(importlib.import_module(module).app).get('/api/integrations/readiness').status_code==404


def test_postgres_no_secret_exposure_or_mutation(postgres_db):
    db=postgres_db; secret='synthetic-private-canary-never-returned'
    db.add(NotificationCredential(provider='sms.native.twilio',ciphertext=secret))
    db.add(SMSProviderConfig(name='twilio',config={'secret':secret},enabled=True,live_authorized=True))
    db.commit(); before=db.scalar(select(func.count()).select_from(NotificationCredential))
    result=readiness(db)
    assert secret not in json.dumps(result,default=str)
    row=next(r for r in result['integrations'] if r['id']=='twilio')
    assert row['credentials_stored'] and row['last_verified_connection'] is None
    assert not row['activation_authorized_by_this_view']
    assert db.scalar(select(func.count()).select_from(NotificationCredential))==before
    assert not db.new and not db.dirty and not db.deleted


def test_admin_route_uses_sanitized_metadata():
    db=Mock(); db.scalars.return_value=[]; db.scalar.return_value=None
    db.execute.side_effect=[[],[],[],Mock(first=lambda:None)]
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[current_user]=lambda:SimpleNamespace(role='admin')
    try:
        response=TestClient(app).get('/api/integrations/readiness')
        assert response.status_code==200
        assert all(r['configuration_status'] in {'not_configured','declared_unverified'} for r in response.json()['integrations'])
        db.commit.assert_not_called()
    finally:app.dependency_overrides.clear()


def test_microwave_inventory_matches_mapping_fields():
    rows={r['id']:r for r in catalog()['integrations']}
    expected=sorted(['carrier.'+k for k in set(CarrierMetrics.model_fields)|{'radio_status','modulation','adaptive_modulation','errors'}|{k for k in ENUMS if k.startswith('alarm_')}]
        + ['link.'+k for k in set(LinkMetrics.model_fields)|{'ethernet_status','firmware_version','hardware_id'}])
    assert rows['racom']['supported_metrics']==expected
    assert rows['aviat']['supported_metrics']==expected


def test_fleet_configuration_is_reported_without_opening_private_registry(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings,'mikrotik_native_config_file','')
    monkeypatch.setattr(settings,'mikrotik_native_registry_file','/private-do-not-open/registry.json')
    db=Mock();db.scalars.return_value=[];db.scalar.return_value=None
    db.execute.side_effect=[[],[],[],Mock(first=lambda:None)]
    row=next(r for r in readiness(db)['integrations'] if r['id']=='mikrotik-native')
    assert row['configuration_status']=='declared_unverified'
    assert row['last_verified_connection'] is None and row['live_acceptance']=='NOT TESTED'


def test_independent_uisp_sources_count_as_configured_without_live_certification(postgres_db,monkeypatch):
    from datetime import datetime,timezone
    from app.core.config import settings
    from app.models.entities import User,UISPServer,Integration
    db=postgres_db;at=datetime.now(timezone.utc)
    monkeypatch.setattr(settings,'uisp_base_url','')
    actor=User(username='readiness-source-test',email='synthetic-ready@example.invalid',password_hash='synthetic-only',role='admin');db.add(actor);db.flush()
    db.add(UISPServer(id='ready-source',name='Private label not returned',origin='https://private-origin.example.invalid',enabled=False,interval_seconds=300,max_items=1000,site_mappings={},revision=1,updated_by=actor.id))
    db.add(Integration(name='uisp:ready-source',last_success_at=at,status='connected'));db.commit()
    result=readiness(db);row=next(r for r in result['integrations'] if r['id']=='uisp')
    assert row['configuration_status']=='declared_unverified' and row['configured_source_count']==1
    assert row['recorded_activity_at']==at and row['last_verified_connection'] is None
    assert row['live_acceptance']=='NOT TESTED' and not row['activation_authorized_by_this_view']
    assert 'private-origin' not in json.dumps(result,default=str) and 'Private label' not in json.dumps(result,default=str)
