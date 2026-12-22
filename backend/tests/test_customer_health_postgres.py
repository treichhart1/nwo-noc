"""Real disposable PostgreSQL migration, projection, privacy and transaction tests."""
from datetime import timedelta
from uuid import uuid4
import pytest
from sqlalchemy import select, text, event
from app.core.config import settings
from app.customer_health.models import HealthServer,HealthBinding,HealthSample,now
from app.customer_health import service
from app.customer_health.libreqos import inventory
from app.notifications.secrets import seal
from test_customer_health import fixture,transport
from test_support_conversations import context,pg_database


@pytest.fixture
def health(context,monkeypatch,tmp_path):
    from cryptography.fernet import Fernet
    key=tmp_path/'vault';key.write_bytes(Fernet.generate_key());key.chmod(0o600)
    monkeypatch.setattr(settings,'notifications_vault_key_file',str(key))
    monkeypatch.setattr(settings,'libreqos_enabled',True)
    monkeypatch.setattr(settings,'integrations_admin_approved',True)
    monkeypatch.setattr(settings,'libreqos_allowed_origins','https://shaper.example.invalid')
    factory,ids,_=context
    with factory.begin() as db:
        row=HealthServer(name='Synthetic shaper '+uuid4().hex,origin='https://shaper.example.invalid',credential=seal(str(key),'synthetic-token'),enabled=True,approved=True,entitlement_note='Synthetic fixture, no licensing claim')
        db.add(row);db.flush();sid=row.id
        digest=inventory(fixture()['/api/v3/shaped_devices'],1000)['circuit-1']
        db.add(HealthBinding(server_id=sid,circuit_id='circuit-1',service_id=ids['service'],approved_by=ids['user'],inventory_digest=digest))
    return factory,ids,sid


def test_collection_failure_staleness_ownership_and_privacy(health):
    factory,ids,sid=health;at=now()
    with factory.begin() as db:
        r=service.poll(db,sid,transport=transport(),at=at)
        assert r['samples']==1
        row=service.evidence(db,ids['service'],at=at)[0]
        assert row['freshness']=='current' and row['evidence_kind']=='fixture'
        assert service.safe_support(db,ids['service'],at=at)['evidence_status']=='unavailable'
        assert service.evidence(db,ids['service'],at=at+timedelta(hours=1))[0]['freshness']=='stale_or_unavailable'
        raw=str(db.scalar(select(HealthSample)).metrics)
        assert '192.0.2' not in raw and 'Synthetic POP' not in raw
    with factory.begin() as db:
        data=fixture();data['/api/v3/shaped_devices'][0]['device_id']='new-owner-device'
        service.poll(db,sid,transport=transport(data),at=at+timedelta(seconds=301))
        assert service.evidence(db,ids['service'],at=at+timedelta(seconds=301))[0]['freshness']=='stale_or_unavailable'
    with factory.begin() as db:
        r=service.poll(db,sid,transport=transport(status=401),at=at+timedelta(seconds=602))
        assert r['error']=='authentication_failed'
        assert service.evidence(db,ids['service'],at=at+timedelta(seconds=602))[0]['freshness']=='stale_or_unavailable'


def test_atomic_rollback_restart_and_no_duplicate_receipt(health):
    from app.integrations.read_only import IntegrationFailure
    factory,ids,sid=health;at=now()
    with factory() as db:
        service.poll(db,sid,transport=transport(),at=at);db.rollback()
    with factory.begin() as db:
        assert not list(db.scalars(select(HealthSample).where(HealthSample.server_id==sid)))
        service.poll(db,sid,transport=transport(),at=at)
    with factory.begin() as db:
        with pytest.raises(IntegrationFailure,match='overlap_skipped'):service.poll(db,sid,transport=transport(),at=at)
        assert len(list(db.scalars(select(HealthSample).where(HealthSample.server_id==sid))))==1


def test_fleet_queries_bounded_and_public_privileges(health):
    factory,ids,sid=health
    with factory.begin() as db:
        service.poll(db,sid,transport=transport())
        calls=[]
        def observe(conn,cursor,statement,*args):
            if statement.lstrip().upper().startswith('SELECT'):calls.append(statement)
        event.listen(db.bind,'before_cursor_execute',observe)
        try:
            rows=service.fleet(db,limit=100)
        finally:event.remove(db.bind,'before_cursor_execute',observe)
        assert len(calls)==2 and any(r['service_id']==ids['service'] for r in rows)
        from sqlalchemy.exc import DBAPIError
        role='healthpub_'+uuid4().hex
        db.execute(text('CREATE ROLE "'+role+'" NOLOGIN'))
        for table in ['customer_health_servers','customer_health_bindings','customer_health_samples','customer_health_server_samples']:
            assert not db.scalar(text('SELECT has_table_privilege(:r,:t,\'SELECT\')'),{'r':role,'t':table})
            with pytest.raises(DBAPIError):
                with db.begin_nested():
                    db.execute(text('SET LOCAL ROLE "'+role+'"'))
                    db.execute(text('SELECT * FROM '+table))
        db.execute(text('DROP ROLE "'+role+'"'))


def test_disabled_no_network_and_encrypted_credentials(health,monkeypatch):
    from app.integrations.read_only import IntegrationFailure
    from app.customer_health.routes import server_view
    factory,ids,sid=health
    with factory.begin() as db:
        row=db.get(HealthServer,sid)
        assert row.credential!='synthetic-token' and 'credential' not in server_view(row)
        row.enabled=False;db.flush()
        with pytest.raises(IntegrationFailure,match='disabled'):service.poll(db,sid,transport=transport())


def test_real_tokens_rbac_secret_redaction_and_default_off(health,monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import get_db
    from app.core.security import create_access_token
    from app.models.entities import User
    factory,ids,sid=health
    def sessions():
        with factory() as db:yield db
    monkeypatch.setitem(app.dependency_overrides,get_db,sessions)
    tokens={}
    with factory.begin() as db:
        for role in ['admin','operator','technician','viewer']:
            row=User(username='health-'+role+'-'+uuid4().hex,email=uuid4().hex+'@example.invalid',password_hash='synthetic-no-login',role=role)
            db.add(row);db.flush();tokens[role]=create_access_token(row.username,user_id=row.id)
    with TestClient(app) as client:
        assert client.get('/api/customer-health').status_code==401
        assert client.get('/api/customer-health/summary').status_code==401
        for role in ['technician','viewer']:
            assert client.get('/api/customer-health',headers={'Authorization':'Bearer '+tokens[role]}).status_code==403
            assert client.get('/api/customer-health/summary',headers={'Authorization':'Bearer '+tokens[role]}).status_code==403
        operator={'Authorization':'Bearer '+tokens['operator']}
        assert client.get('/api/customer-health',headers=operator).status_code==200
        counts=client.get('/api/customer-health/summary',headers=operator)
        assert counts.status_code==200 and counts.json()['counts_reconciled']
        assert client.get('/api/customer-health/servers',headers=operator).status_code==403
        admin={'Authorization':'Bearer '+tokens['admin']}
        response=client.get('/api/customer-health/servers',headers=admin)
        assert response.status_code==200 and 'synthetic-token' not in response.text and 'credential"' not in response.text
        body={'name':'Bad endpoint','origin':'http://127.0.0.1','api_key':'private-redaction-sentinel','stale_seconds':0}
        response=client.put('/api/customer-health/servers/0',json=body,headers=admin)
        assert response.status_code==422 and 'private-redaction-sentinel' not in response.text
        preview=client.post('/api/customer-health/services/'+str(ids['service'])+'/ticket-preparation',headers=operator)
        assert preview.status_code==200 and preview.json()['ticket_created'] is False
        monkeypatch.setattr(settings,'libreqos_enabled',False)
        response=client.post('/api/customer-health/servers/'+str(sid)+'/test',headers=admin)
        assert response.status_code==409 and response.json()['detail']=='disabled'


def test_multiple_shapers_and_service_associations_are_not_summed(health):
    factory,ids,sid=health
    with factory.begin() as db:
        service.poll(db,sid,transport=transport())
        source=db.get(HealthServer,sid)
        second=HealthServer(name='Second synthetic '+uuid4().hex,origin=source.origin,credential=source.credential,enabled=True,approved=True)
        db.add(second);db.flush()
        digest=inventory(fixture()['/api/v3/shaped_devices'],1000)['circuit-1']
        db.add(HealthBinding(server_id=second.id,circuit_id='circuit-1',service_id=ids['service'],approved_by=ids['user'],inventory_digest=digest));db.flush()
        service.poll(db,second.id,transport=transport())
        rows=service.evidence(db,ids['service'])
        assert len(rows)==2 and {r['server_id'] for r in rows}=={sid,second.id}
        assert all(r['metrics']['throughput_mbps']['down']==96 for r in rows)


def test_concurrent_poll_claims_are_nonblocking_and_complete(health):
    from app.integrations.read_only import IntegrationFailure
    factory,ids,sid=health
    with factory() as first, factory() as second:
        first.execute(text('SELECT pg_advisory_xact_lock(139001,:id)'),{'id':sid})
        with pytest.raises(IntegrationFailure,match='overlap_skipped'):service.poll(second,sid,transport=transport())
        second.rollback();first.rollback()
    with factory.begin() as db:
        assert service.poll(db,sid,transport=transport())['samples']==1


def test_current_support_projection_never_exposes_infrastructure(health):
    factory,ids,sid=health
    with factory.begin() as db:
        service.poll(db,sid,transport=transport())
        sample=db.scalar(select(HealthSample).where(HealthSample.server_id==sid))
        sample.evidence_kind='native_read'  # synthetic stored-evidence boundary test; no live compatibility claim
        db.flush()
        response=service.safe_support(db,ids['service'])
        assert response=={'evidence_status':'current','performance_review_recommended':True,'restoration_estimate':None}
        assert not any(word in str(response) for word in ['shaper','circuit','192.0.2','100 Mbps'])
        sample.observed_at=now()-timedelta(hours=1);db.flush()
        assert service.safe_support(db,ids['service'])['evidence_status']=='unavailable'


def test_attention_filter_matches_current_advisory_rules_and_staleness(health):
    factory,ids,sid=health
    with factory.begin() as db:
        service.poll(db,sid,transport=transport())
        rows=service.fleet(db,site_id=ids['site'],attention_only=True)
        assert [r['service_id'] for r in rows]==[ids['service']]
        sample=db.scalar(select(HealthSample).where(HealthSample.server_id==sid))
        sample.observed_at=now()-timedelta(hours=1);db.flush()
        assert service.fleet(db,site_id=ids['site'],attention_only=True)==[]


def test_optional_retention_preserves_core_monitoring_and_current_health(health):
    from app.customer_health.models import HealthServerSample
    from app.models.entities import TelemetrySample
    from sqlalchemy import func
    factory,ids,sid=health
    with factory.begin() as db:
        service.poll(db,sid,transport=transport())
        before=db.scalar(select(func.count()).select_from(TelemetrySample))
        db.add(HealthSample(server_id=sid,circuit_id='circuit-1',observed_at=now()-timedelta(days=31),inventory_digest='a'*64,metrics={},evidence_kind='fixture'))
        db.add(HealthServerSample(server_id=sid,observed_at=now()-timedelta(days=31),metrics={},evidence_kind='fixture'));db.flush()
        assert service.prune(db)==2
        assert db.scalar(select(func.count()).select_from(TelemetrySample))==before
        assert len(list(db.scalars(select(HealthSample).where(HealthSample.server_id==sid))))==1


@pytest.mark.parametrize('change',['ambiguous','stale_service','deleted_account'])
def test_canonical_mapping_changes_invalidate_fresh_shaper_evidence(health,change):
    from app.customers.models import CustomerService,CustomerAccount
    factory,ids,sid=health
    with factory.begin() as db:
        service.poll(db,sid,transport=transport())
        canonical=db.get(CustomerService,ids['service'])
        if change=='ambiguous':canonical.mapping_state='ambiguous'
        elif change=='stale_service':canonical.last_synced_at=now()-timedelta(days=2)
        else:db.get(CustomerAccount,ids['customer']).source_deleted_at=now()
        db.flush()
        assert service.evidence(db,ids['service'])[0]['freshness']=='stale_or_unavailable'
        assert service.safe_support(db,ids['service'])['evidence_status']=='unavailable'
        assert service.fleet(db,site_id=ids['site'],attention_only=True)==[]
        with pytest.raises(ValueError):service.ticket_preparation(db,ids['service'])


def test_ap_identity_requires_documented_sector_and_matching_site(health):
    from app.models.entities import Sector
    from app.customers.models import CustomerService
    factory,ids,sid=health
    with factory.begin() as db:
        assert service.fleet(db,site_id=ids['site'])[0]['access_point_id'] is None
        sector=Sector(name='Synthetic verified AP sector '+uuid4().hex,site_id=ids['site'],device_id=ids['device']);db.add(sector);db.flush()
        db.get(CustomerService,ids['service']).sector_id=sector.id;db.flush()
        assert service.fleet(db,site_id=ids['site'])[0]['access_point_id']==ids['device']
        db.get(CustomerService,ids['service']).site_id=None;db.flush()
        assert next(r for r in service.fleet(db) if r['service_id']==ids['service'])['access_point_id'] is None


def test_binding_capacity_is_fail_closed_before_remote_collection(health):
    factory,ids,sid=health
    with factory.begin() as db:
        db.get(HealthServer,sid).reviewed_circuit_cap=1
        db.add(HealthBinding(server_id=sid,circuit_id='stale-extra-circuit',service_id=ids['service'],approved_by=ids['user'],inventory_digest='a'*64));db.flush()
        seen=[]
        result=service.poll(db,sid,transport=transport(seen=seen))
        assert result['status']=='error' and result['error']=='limit_exceeded'
        assert seen==[]
        assert not list(db.scalars(select(HealthSample).where(HealthSample.server_id==sid)))


def test_administration_cannot_add_bindings_beyond_reviewed_capacity(health):
    from fastapi import HTTPException
    from app.customer_health.routes import bind,BindingInput
    from app.models.entities import User
    factory,ids,sid=health
    with factory.begin() as db:
        db.get(HealthServer,sid).reviewed_circuit_cap=1;db.flush()
        with pytest.raises(HTTPException) as error:
            bind(sid,BindingInput(circuit_id='extra-circuit',service_id=ids['service'],inventory_digest='a'*64),db,db.get(User,ids['user']))
        assert error.value.status_code==409


def test_enabled_configuration_refuses_capacity_below_registry(health):
    from fastapi import HTTPException
    from app.customer_health.routes import configure,ServerInput
    from app.models.entities import User
    factory,ids,sid=health
    with factory.begin() as db:
        db.add(HealthBinding(server_id=sid,circuit_id='extra-reviewed-circuit',service_id=ids['service'],approved_by=ids['user'],inventory_digest='a'*64))
    with factory() as db:
        server=db.get(HealthServer,sid)
        body=ServerInput(name=server.name,origin=server.origin,enabled=True,approved=True,reviewed_circuit_cap=1,entitlement_note='Synthetic entitlement review only')
        with pytest.raises(HTTPException) as error:
            configure(sid,body,db,db.get(User,ids['user']))
        assert error.value.status_code==422
    with factory() as db:
        assert db.get(HealthServer,sid).reviewed_circuit_cap==1000


@pytest.mark.parametrize('change',['current','stale_sample','future_sample','wrong_source','missing_binding','failed_source','stale_binding'])
def test_bulk_uisp_observations_do_not_require_a_native_job_or_claim_reachability(health,change):
    from app.models.entities import Device,TelemetrySample,Integration,IntegrationBinding
    factory,ids,_=health;at=now();source='uisp:health-'+uuid4().hex[:12]
    with factory.begin() as db:
        device=db.get(Device,ids['device']);device.source=source;device.monitor_last_checked_at=None;device.monitor_status='unknown'
        sample_at=at-timedelta(seconds=400) if change=='stale_sample' else at+timedelta(seconds=1) if change=='future_sample' else at-timedelta(seconds=20)
        db.add(TelemetrySample(device_id=device.id,sampled_at=sample_at,raw_data={'rf_metrics_v1':{'rssi_dbm':-65},'uisp_observation_v1':{'source':'uisp:other' if change=='wrong_source' else source}}))
        db.add(Integration(name=source,status='error' if change=='failed_source' else 'connected',last_sync_at=at,last_success_at=at))
        if change!='missing_binding':db.add(IntegrationBinding(integration=source,kind='device',external_id=device.external_id,device_id=device.id,observed_at=at-timedelta(seconds=400) if change=='stale_binding' else sample_at,received_at=at,values={},digest='a'*64))
        db.flush()
        row=next(r for r in service.fleet(db,at=at) if r['service_id']==ids['service'])
        assert row['health']['state']==('telemetry_observed' if change=='current' else 'unknown')
        assert row['device_status']=='unavailable'
        assert row['health']['state'] not in {'observed_up','healthy'}
        assert service.summary(db,at=at)['counts_reconciled']


def test_profile_projects_legacy_nonfinite_without_rewriting_history(health):
 from types import SimpleNamespace
 from fastapi.testclient import TestClient
 from app.main import app
 from app.core.database import get_db
 from app.api.deps import current_user
 from app.models.entities import TelemetrySample
 from app.customer_support.diagnostics import collect
 factory,ids,_=health
 with factory.begin() as db:
  sample=db.scalar(select(TelemetrySample).where(TelemetrySample.device_id==ids['device']));sample.latency_ms=float('nan');db.flush()
  app.dependency_overrides[get_db]=lambda:db;app.dependency_overrides[current_user]=lambda:SimpleNamespace(role='admin',is_active=True)
  try:
   safe,private=collect(db,ids['customer'],ids['service'])
   with TestClient(app,raise_server_exceptions=False) as http:response=http.get('/api/customer-health/services/'+str(ids['service']))
   print({'profile_http':response.status_code,'public_invalid_latency_unavailable':safe['measurements']['latency_ms'] is None})
   assert response.status_code==200,response.text
   assert safe['measurements']['latency_ms'] is None
   assert private['history'][0]['latency_ms'] is None
   assert private['capabilities']['latency_ms']=='unavailable'
   db.refresh(sample)
   import math
   assert math.isnan(sample.latency_ms)
  finally:
   app.dependency_overrides.pop(get_db,None);app.dependency_overrides.pop(current_user,None)
