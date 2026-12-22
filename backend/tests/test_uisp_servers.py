"""Independent documented GET fixtures, real PostgreSQL, no vendor connections."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from uuid import uuid4
import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema
from app.core.config import settings, Settings
from app.models.entities import User, Device, Site, NetworkLink, Sector, Integration, IntegrationBinding, UISPServer, AuditLog, TelemetrySample, RFCollectionRun
from app.notifications.models import NotificationCredential
from app.integrations import uisp_servers as service
from app.integrations.read_only import IntegrationFailure
from app.integrations.uisp import sync_uisp
from test_rf_postgres_integration import postgres_db

NOW=datetime.now(timezone.utc)
TOKENS={'east':'synthetic-east-readonly-canary','west':'synthetic-west-readonly-canary'}

@pytest.fixture
def configured(monkeypatch,tmp_path):
    key=tmp_path/'vault.key';key.write_bytes(Fernet.generate_key());key.chmod(0o600)
    for name,value in dict(offline_mode=False,integrations_admin_approved=True,uisp_enabled=False,
        uisp_servers_enabled=True,uisp_base_url='',uisp_allowed_origins='https://east.example.invalid,https://west.example.invalid',
        uisp_verify_tls=True,notifications_vault_key_file=str(key),rf_collection_enabled=True,
        rf_history_pruning_enabled=False,rf_scheduler_spool_dir=str(tmp_path/'spool')).items():monkeypatch.setattr(settings,name,value)
    return key

def actor(db):
    row=User(username='uisp-server-admin',email='uisp-admin@example.invalid',password_hash='synthetic-not-a-password',role='admin')
    db.add(row);db.commit();return row

def enroll(db,id,user,**changes):
    config={'name':id.title(),'origin':f'https://{id}.example.invalid','enabled':True,**changes}
    service.configure(db,id,config,user)
    result=service.store_token(db,id,{'token':TOKENS[id]},user)
    return service.approve(db,id,{'confirm':True,'reference':'synthetic-offline-contract','fingerprint':result['fingerprint']},user)

def payload(id,*,same_site=False,same_mac=False):
    name='Shared site' if same_site else id.title()+' tower'
    mac='AA:BB:CC:00:00:01' if id=='east' or same_mac else 'AA:BB:CC:00:00:02'
    return {'devices':[{'identification':{'id':'radio-1','name':id+' radio','vendor':'Ubiquiti','mac':mac,'authorized':True,'site':{'id':'tower-1','name':name}},
                        'ipAddress':'192.0.2.1' if id=='east' else '192.0.2.2','overview':{'status':'online','lastSeen':NOW.isoformat()},
                        'radio':{'rssi_dbm':-65 if id=='east' else -88,'snr_db':30},'token':TOKENS[id]}],
            'sites':[{'id':'tower-1','name':name},{'id':'pop-1','name':id.title()+' POP','type':'pop'}],
            'links':[{'id':'link-1','name':id+' backhaul','fromSiteId':'pop-1','toSiteId':'tower-1','toDeviceId':'radio-1','capacityMbps':500}],
            'sectors':[{'id':'sector-1','name':id+' sector','siteId':'tower-1','deviceId':'radio-1','frequencyMhz':5800,'channelWidthMhz':40}]}

def transport(id,data,*,status=200,after_devices=None):
    calls=[]
    def respond(req):
        assert req.method=='GET' and req.url.host==id+'.example.invalid'
        assert req.headers['x-auth-token']==TOKENS[id]
        resource=req.url.path.rsplit('/',1)[-1];assert resource in {'devices','sites','links','sectors'}
        calls.append(resource)
        if resource=='devices' and after_devices:after_devices()
        return httpx.Response(status,json=deepcopy(data.get(resource,[])))
    return httpx.MockTransport(respond),calls


def test_independent_server_ids_relations_rf_vault_and_legacy_preserved(postgres_db,configured):
    db=postgres_db;user=actor(db)
    old=Device(source='uisp',external_id='radio-1',name='Existing legacy radio',raw_data={'operator_owned':'retained'});db.add(old);db.commit()
    for id in TOKENS:enroll(db,id,user)
    ts={id:transport(id,payload(id))[0] for id in TOKENS}
    result=service.sync_sources(db,now=NOW,transports=ts)
    assert result['ok'] and result['imported']==2 and result['failed_sources']==0
    devices={d.source:d for d in db.scalars(select(Device))}
    assert len(devices)==3 and devices['uisp'].id==old.id and old.name=='Existing legacy radio'
    assert devices['uisp'].raw_data=={'operator_owned':'retained'}
    assert devices['uisp:east'].id!=devices['uisp:west'].id
    for id in TOKENS:
        source=service.namespace(id);d=devices[source]
        sector=db.scalar(select(Sector).where(Sector.device_id==d.id));assert sector.site_id==d.wisp_site_id
        link=db.scalar(select(NetworkLink).where(NetworkLink.z_device_id==d.id));assert link.z_site_id==d.wisp_site_id
        sample=db.scalar(select(TelemetrySample).where(TelemetrySample.device_id==d.id))
        assert sample.raw_data['rf_metrics_v1']['rssi_dbm']==(-65 if id=='east' else -88)
    stored=' '.join(db.scalars(select(NotificationCredential.ciphertext)))
    public=json.dumps(service.list_servers(db),default=str)+json.dumps([d.raw_data for d in devices.values()])
    assert all(value not in stored+public for value in TOKENS.values())
    assert db.scalar(select(func.count()).select_from(IntegrationBinding).where(IntegrationBinding.integration.like('uisp:%')))==10
    again=service.sync_sources(db,now=NOW+timedelta(seconds=301),transports=ts)
    assert again['ok'] and db.scalar(select(func.count()).select_from(Device))==3


def test_one_failed_source_does_not_rollback_or_poison_other_server(postgres_db,configured,caplog):
    db=postgres_db;user=actor(db)
    for id in TOKENS:enroll(db,id,user)
    east,_=transport('east',{},status=401);west,_=transport('west',payload('west'))
    result=service.sync_sources(db,now=NOW,transports={'east':east,'west':west})
    assert not result['ok'] and result['failed_sources']==1 and result['imported']==1
    states={r.name:r for r in db.scalars(select(Integration))}
    assert states['uisp:east'].last_error=='authentication_failed' and states['uisp:east'].last_success_at is None
    assert states['uisp:west'].status=='connected' and states['uisp:west'].last_success_at==NOW
    assert all(t not in caplog.text+json.dumps(result) for t in TOKENS.values())


def test_site_name_collision_needs_review_and_does_not_rewrite_canonical_site(postgres_db,configured):
    db=postgres_db;user=actor(db)
    site=Site(name='Shared site',address='Operator-owned address');db.add(site);db.commit()
    enroll(db,'east',user,site_mappings={'tower-1':site.id})
    t,_=transport('east',payload('east',same_site=True));assert service.sync_server(db,'east',transport=t,now=NOW)['imported']==1
    assert site.name=='Shared site' and site.address=='Operator-owned address'
    enroll(db,'west',user)
    t,_=transport('west',payload('west',same_site=True));service.sync_server(db,'west',transport=t,now=NOW)
    assert db.scalar(select(Integration).where(Integration.name=='uisp:west')).status=='degraded'
    assert db.scalar(select(IntegrationBinding).where(IntegrationBinding.integration=='uisp:west',IntegrationBinding.kind=='site',IntegrationBinding.external_id=='tower-1')) is None
    assert db.scalar(select(Device).where(Device.source=='uisp:west')).wisp_site_id is None
    assert db.scalar(select(func.count()).select_from(Site).where(Site.name=='Shared site'))==1


def test_shared_mac_is_not_automatically_associated_across_servers(postgres_db,configured):
    db=postgres_db;user=actor(db)
    for id in TOKENS:enroll(db,id,user)
    for id in TOKENS:
        t,_=transport(id,payload(id,same_mac=True));service.sync_server(db,id,transport=t,now=NOW)
    assert db.scalar(select(func.count()).select_from(Device))==1
    assert db.scalar(select(Integration).where(Integration.name=='uisp:west')).last_skipped_count>=1
    assert db.scalar(select(IntegrationBinding).where(IntegrationBinding.integration=='uisp:west',IntegrationBinding.kind=='device')) is None


def test_secret_or_config_change_revokes_grant_and_host_scope_cannot_be_widened(postgres_db,configured,monkeypatch):
    db=postgres_db;user=actor(db);old=enroll(db,'east',user)
    service.store_token(db,'east',{'token':TOKENS['east']+'-changed'},user)
    with pytest.raises(IntegrationFailure,match='disabled'):service.sync_server(db,'east',transport=httpx.MockTransport(lambda r:pytest.fail('unapproved network')))
    with pytest.raises(ValueError,match='changed'):service.approve(db,'east',{'confirm':True,'reference':'new-review','fingerprint':old['fingerprint']},user)
    current=service.view(db,db.get(UISPServer,'east'))
    monkeypatch.setattr(settings,'uisp_allowed_origins','https://west.example.invalid')
    with pytest.raises(ValueError,match='authorization'):service.approve(db,'east',{'confirm':True,'reference':'new-review','fingerprint':current['fingerprint']},user)
    assert not service.view(db,db.get(UISPServer,'east'))['host_enabled']


def test_interval_is_persistent_no_manual_bypass_or_sliding_failure_budget(postgres_db,configured):
    db=postgres_db;user=actor(db);enroll(db,'east',user);t,calls=transport('east',payload('east'))
    service.sync_server(db,'east',transport=t,now=NOW);assert len(calls)==4
    with pytest.raises(IntegrationFailure,match='rate_limited'):service.sync_server(db,'east',transport=t,now=NOW+timedelta(seconds=299))
    assert len(calls)==4
    state=db.scalar(select(Integration).where(Integration.name=='uisp:east'));assert state.last_attempt_at==NOW and state.status=='connected'
    result=service.sync_sources(db,now=NOW+timedelta(seconds=299),transports={'east':t},respect_intervals=True)
    assert result['sources']==[] and len(calls)==4


@pytest.mark.parametrize('role',['operator','technician','viewer'])
def test_configuration_and_credentials_require_administrator(postgres_db,configured,role):
    actor=SimpleNamespace(role=role,is_active=True,id=1)
    with pytest.raises(PermissionError):service.configure(postgres_db,'east',{'name':'East','origin':'https://east.example.invalid'},actor)
    with pytest.raises(PermissionError):service.store_token(postgres_db,'east',{'token':'not-stored'},actor)


@pytest.mark.parametrize('change',[{'origin':'http://east.example.invalid'},{'origin':'https://east.example.invalid/private'},
    {'origin':'https://user:secret@east.example.invalid'},{'interval_seconds':True},{'max_items':2501},{'site_mappings':{'tower-1':True}}])
def test_invalid_configuration_is_rejected_without_server_or_secret(postgres_db,configured,change):
    db=postgres_db;user=actor(db)
    with pytest.raises(ValueError):service.configure(db,'east',{'name':'East','origin':'https://east.example.invalid',**change},user)
    assert db.scalar(select(func.count()).select_from(UISPServer))==0 and db.scalar(select(func.count()).select_from(NotificationCredential))==0


def test_revocation_during_fetch_is_seen_on_next_operation_in_real_committed_transactions(postgres_db,configured):
    base=postgres_db.get_bind().engine
    name='noc142_'+uuid4().hex
    engine=base.execution_options(schema_translate_map={None:name})
    tables=[User.__table__,Integration.__table__,UISPServer.__table__,NotificationCredential.__table__,AuditLog.__table__,RFCollectionRun.__table__]
    with base.begin() as c:c.execute(CreateSchema(name))
    try:
        User.metadata.create_all(engine,tables=tables)
        with Session(engine) as db:
            user=actor(db);enroll(db,'east',user)
            def revoke():
                with Session(engine) as other:service.revoke(other,'east',other.get(User,user.id))
            t,calls=transport('east',payload('east'),after_devices=revoke)
            with pytest.raises(IntegrationFailure,match='disabled'):service.sync_server(db,'east',transport=t,now=NOW)
            assert calls==['devices']
            db.expire_all();assert not db.get(UISPServer,'east').enabled
            assert db.scalar(select(Integration).where(Integration.name=='uisp:east')).last_error=='disabled'
    finally:
        with base.begin() as c:c.execute(DropSchema(name,cascade=True))


def test_private_api_roles_and_validation_never_echo_credentials(postgres_db,configured,monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import get_db
    from app.api.deps import current_user
    db=postgres_db;user=actor(db)
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[current_user]=lambda:user
    try:
        with TestClient(app) as client:
            endpoint='/api/integrations/uisp/servers'
            user.role='operator'
            assert client.get(endpoint).status_code==403
            assert client.put(endpoint+'/east',json={'name':'East','origin':'https://east.example.invalid'}).status_code==403
            user.role='admin'
            assert client.put(endpoint+'/east',json={'name':'East','origin':'https://east.example.invalid','enabled':True}).status_code==200
            secret='private-secret-must-not-return'
            result=client.put(endpoint+'/east/credentials',json={'token':{'unexpected':secret}})
            assert result.status_code==422 and secret not in result.text
            result=client.put(endpoint+'/east/credentials',json={'token':secret})
            assert result.status_code==200 and secret not in result.text
            monkeypatch.setattr(settings,'offline_mode',True)
            result=client.post(endpoint+'/east/authorize',json={'confirm':True,'reference':'synthetic-only','fingerprint':result.json()['fingerprint']})
            assert result.status_code==400
            assert client.post(endpoint+'/east/sync').status_code==409
            user.role='viewer'
            assert client.post(endpoint+'/east/sync').status_code==403
    finally:
        app.dependency_overrides.pop(get_db,None);app.dependency_overrides.pop(current_user,None)


def test_replayed_vendor_observation_does_not_create_fresh_rf_history(postgres_db,configured):
    db=postgres_db;user=actor(db);enroll(db,'east',user)
    data=payload('east');observed=NOW-timedelta(seconds=100)
    data['devices'][0]['overview']['lastSeen']=observed.isoformat()
    http,_=transport('east',data)
    first=service.sync_server(db,'east',transport=http,now=NOW)
    assert first['rf_collection']['staged']==1
    sample=db.scalar(select(TelemetrySample));assert sample.sampled_at==observed
    for seconds in [301,602,1000]:
        result=service.sync_server(db,'east',transport=http,now=NOW+timedelta(seconds=seconds))
        assert result['rf_collection']['staged']==0 and result['rf_collection']['skipped']==1
    assert db.scalar(select(func.count()).select_from(TelemetrySample))==1
    assert db.scalar(select(TelemetrySample)).sampled_at==observed
    # A new, current vendor observation is independently accepted.
    data['devices'][0]['overview']['lastSeen']=(NOW+timedelta(seconds=1400)).isoformat()
    http,_=transport('east',data)
    result=service.sync_server(db,'east',transport=http,now=NOW+timedelta(seconds=1400))
    assert result['rf_collection']['staged']==1
    assert db.scalar(select(func.count()).select_from(TelemetrySample))==2


def test_live_clock_uses_receipt_after_response_not_poll_start(postgres_db,configured):
    db=postgres_db;user=actor(db);enroll(db,'east',user);observations=[]
    def respond(req):
        resource=req.url.path.rsplit('/',1)[-1];data=payload('east')
        stamp=datetime.now(timezone.utc);data['devices'][0]['overview']['lastSeen']=stamp.isoformat()
        if resource=='devices':observations.append(stamp)
        return httpx.Response(200,json=data[resource])
    result=service.sync_sources(db,transports={'east':httpx.MockTransport(respond)})
    assert result['ok'] and result['sources'][0]['rf_collection']['staged']==1
    sample=db.scalar(select(TelemetrySample));assert sample.sampled_at==observations[0]
    assert datetime.fromisoformat(sample.raw_data['uisp_observation_v1']['received_at'])>=sample.sampled_at


def test_collected_bulk_radio_evidence_reaches_canonical_customer_health(postgres_db,configured):
    from app.customers.models import CustomerAccount,CustomerService
    from app.customer_health.service import fleet,summary
    db=postgres_db;user=actor(db);enroll(db,'east',user)
    http,_=transport('east',payload('east'))
    assert service.sync_server(db,'east',transport=http,now=NOW)['rf_collection']['staged']==1
    radio=db.scalar(select(Device).where(Device.source=='uisp:east'))
    account=CustomerAccount(external_id='synthetic-uisp-health',name='Synthetic mapped customer',source_updated_at=NOW,last_synced_at=NOW);db.add(account);db.flush()
    customer_service=CustomerService(customer_id=account.id,external_id='synthetic-uisp-health-service',status='active',service_type='wireless',mapping_state='verified',site_id=radio.wisp_site_id,device_id=radio.id,source_updated_at=NOW,last_synced_at=NOW);db.add(customer_service);db.flush()
    result=next(r for r in fleet(db,at=NOW) if r['service_id']==customer_service.id)
    assert result['health']['state']=='telemetry_observed'
    assert result['device_status']=='unavailable'  # No TCP check or service guarantee invented.
    assert result['health']['observed_at']==NOW.isoformat()
    assert summary(db,at=NOW)['counts_reconciled']
    for n in range(1,7):
        at=NOW+timedelta(seconds=301*n);data=payload('east')
        data['devices'][0]['overview']['lastSeen']=at.isoformat()
        if n<=3:data['devices'][0]['radio']={'rssi_dbm':-88,'snr_db':12}
        http,_=transport('east',data)
        assert service.sync_server(db,'east',transport=http,now=at)['rf_collection']['staged']==1
        row=next(r for r in fleet(db,at=at) if r['service_id']==customer_service.id)
        if n==3:assert row['health']['state']=='degraded'
        if n==6:assert row['health']['state']=='telemetry_observed'
        assert summary(db,at=at)['counts_reconciled']
    # Retained raw metrics stay present after loss of current source availability.
    source=db.scalar(select(Integration).where(Integration.name=='uisp:east'));source.status='error';db.flush()
    assert next(r for r in fleet(db,at=at) if r['service_id']==customer_service.id)['health']['state']=='unknown'
    assert db.scalar(select(func.count()).select_from(TelemetrySample))==7
