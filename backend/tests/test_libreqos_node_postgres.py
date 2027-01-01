"""Actual disposable PostgreSQL contract persistence, role and history acceptance."""
from datetime import timedelta
from uuid import uuid4
import pytest
from sqlalchemy import select,func,text
from app.core.config import settings
from app.customer_health.models import HealthServer,HealthBinding,HealthSample,HealthServerSample,now
from app.customer_health import service,node_api,telemetry
from app.customer_health.routes import configure,ServerInput,bind,BindingInput,telemetry_history
from app.notifications.secrets import seal
from app.models.entities import User
from app.integrations.read_only import IntegrationFailure
from test_support_conversations import context,pg_database
from test_libreqos_node import fixture,transport


@pytest.fixture
def node(context,monkeypatch):
    factory,ids,key=context
    monkeypatch.setattr(settings,'notifications_vault_key_file',str(key))
    monkeypatch.setattr(settings,'libreqos_enabled',True)
    monkeypatch.setattr(settings,'integrations_admin_approved',True)
    monkeypatch.setattr(settings,'libreqos_allowed_origins','https://shaper.example.invalid,https://second.example.invalid')
    with factory.begin() as db:
        server=HealthServer(name='Synthetic node '+uuid4().hex,origin='https://shaper.example.invalid',credential=seal(str(key),'synthetic-token'),enabled=True,approved=True,contract_profile=node_api.PROFILE,retention_days=365,entitlement_note='Synthetic reviewed capacity; not live entitlement')
        db.add(server);db.flush();sid=server.id
    return factory,ids,sid


def test_unbound_bulk_persistence_current_binding_and_missing_inventory(node):
    factory,ids,sid=node;at=now();data=fixture()
    with factory.begin() as db:
        result=service.poll(db,sid,transport=transport(data),at=at)
        assert result['samples']==1
        sample=db.scalar(select(HealthSample).where(HealthSample.server_id==sid));assert sample.inventory_digest==node_api.stable_identity('synthetic-0')
        assert '2001:db8' not in str(sample.metrics)
        assert 'inventory' not in db.scalar(select(HealthServerSample).where(HealthServerSample.server_id==sid)).metrics
        bind(sid,BindingInput(circuit_id='synthetic-0',service_id=ids['service'],inventory_digest=sample.inventory_digest),db,db.get(User,ids['user']))
    with factory.begin() as db:
        result=service.poll(db,sid,transport=transport(data),at=at+timedelta(seconds=301))
        assert result['samples']==1 and len(list(db.scalars(select(HealthBinding).where(HealthBinding.server_id==sid))))==1
        rows=service.evidence(db,ids['service'],at=at+timedelta(seconds=301));assert rows[0]['freshness']=='current'
        assert service.safe_projection(rows)['evidence_status']=='unavailable' # fixture cannot reach customer AI as live data
        missing=fixture();missing['/all_circuits_combined']=[]
        service.poll(db,sid,transport=transport(missing),at=at+timedelta(seconds=602))
        latest=db.scalar(select(HealthSample).where(HealthSample.server_id==sid).order_by(HealthSample.observed_at.desc()).limit(1))
        assert latest.metrics['availability']=='unavailable_or_idle' and db.scalar(select(func.count()).select_from(HealthBinding).where(HealthBinding.server_id==sid))==1
        assert not service.evidence(db,ids['service'],at=at+timedelta(seconds=602))[0]['findings']


def test_failure_backoff_revokes_freshness_and_recovers_without_duplicate(node):
    factory,ids,sid=node;at=now()
    with factory.begin() as db:
        service.poll(db,sid,transport=transport(),at=at)
        db.add(HealthBinding(server_id=sid,circuit_id='synthetic-0',service_id=ids['service'],approved_by=ids['user'],inventory_digest=node_api.stable_identity('synthetic-0')))
    with factory.begin() as db:
        r=service.poll(db,sid,transport=transport(statuses={'/qoo':403}),at=at+timedelta(seconds=301));assert r['error']=='authentication_failed'
        assert service.evidence(db,ids['service'],at=at+timedelta(seconds=301))[0]['freshness']=='stale_or_unavailable'
    with factory.begin() as db:
        with pytest.raises(IntegrationFailure,match='overlap_skipped'):service.poll(db,sid,transport=transport(),at=at+timedelta(seconds=602))
    with factory.begin() as db:
        assert service.poll(db,sid,transport=transport(),at=at+timedelta(seconds=902))['status']=='connected'
        assert db.get(HealthServer,sid).consecutive_failures==0
        assert db.scalar(select(func.count()).select_from(HealthSample).where(HealthSample.server_id==sid))==2


def test_multiple_sources_same_circuit_are_independent_and_atomic(node):
    factory,ids,sid=node;at=now()
    with factory.begin() as db:
        second=HealthServer(name='Second '+uuid4().hex,origin='https://second.example.invalid',credential=seal(settings.notifications_vault_key_file,'synthetic-token'),enabled=True,approved=True,contract_profile=node_api.PROFILE,entitlement_note='Synthetic only')
        db.add(second);db.flush();other=second.id
        service.poll(db,sid,transport=transport(),at=at);service.poll(db,other,transport=transport(),at=at)
        assert db.scalar(select(func.count()).select_from(HealthSample).where(HealthSample.server_id.in_([sid,other])))==2
    with factory() as db:
        service.poll(db,sid,transport=transport(),at=at+timedelta(seconds=301));db.rollback()
    with factory.begin() as db:
        assert db.scalar(select(func.count()).select_from(HealthSample).where(HealthSample.server_id.in_([sid,other])))==2
        with pytest.raises(IntegrationFailure):service.poll(db,sid,transport=transport(),at=at)


def test_daily_weekly_monthly_aggregation_preserves_null_zero_and_long_history(node):
    factory,ids,sid=node;at=now()
    with factory.begin() as db:
        server=db.get(HealthServer,sid)
        for i,value in enumerate([0,None,100]):
            m={'throughput_mbps':{'down':value,'up':None}}
            db.add(HealthSample(server_id=sid,circuit_id='history',observed_at=at-timedelta(days=60,seconds=i),inventory_digest='a'*64,metrics=m,evidence_kind='fixture'))
        for i,value in enumerate([0,None,4]):
            db.add(HealthServerSample(server_id=sid,observed_at=at-timedelta(days=60,seconds=i),metrics={'network':{'device_counts':{'unknown_ips':value}}},evidence_kind='fixture'))
        db.flush()
        for resolution in ['day','week','month']:
            counts=telemetry.history(db,server,days=90,resolution=resolution,metric='unknown_ip_count')
            assert counts['samples'][0]['down_mean']==2 and counts['samples'][0]['down_count']==2
            assert counts['samples'][0]['up_mean'] is None

            h=telemetry.history(db,server,circuit_id='history',days=90,resolution=resolution)
            assert len(h['samples'])==1 and h['samples'][0]['down_mean']==50 and h['samples'][0]['down_count']==2
            assert h['samples'][0]['up_mean'] is None and h['samples'][0]['up_count']==0
        assert service.prune(db,at=at)==0
        server.retention_days=30;db.flush();assert service.prune(db,at=at)==6


def test_private_paged_projection_hides_key_and_opaque_details(node):
    factory,ids,sid=node
    with factory.begin() as db:
        service.poll(db,sid,transport=transport(fixture(60)))
        server=db.get(HealthServer,sid);page=telemetry.circuits(db,server,0,50)
        assert len(page['items'])==50 and page['total']==60
        assert len(telemetry.circuits(db,server,50,50)['items'])==10
        assert 'inventory' not in telemetry.server_projection(server.queue_totals)
        assert 'synthetic-token' not in str(page) and 'shaper.example' not in str(page)
        role='nodepub_'+uuid4().hex;db.execute(text('CREATE ROLE "'+role+'" NOLOGIN'))
        for table in ['customer_health_servers','customer_health_samples','customer_health_server_samples','customer_health_bindings']:
            assert not db.scalar(text("SELECT has_table_privilege(:r,:t,'SELECT')"),{'r':role,'t':table})
        db.execute(text('DROP ROLE "'+role+'"'))


def test_profile_change_does_not_reuse_existing_bindings(node):
    from fastapi import HTTPException
    factory,ids,sid=node
    with factory.begin() as db:
        db.add(HealthBinding(server_id=sid,circuit_id='synthetic-0',service_id=ids['service'],approved_by=ids['user'],inventory_digest=node_api.stable_identity('synthetic-0')));db.flush()
        with pytest.raises(HTTPException) as err:
            configure(sid,ServerInput(name='New legacy profile',origin='https://shaper.example.invalid'),db,db.get(User,ids['user']))
        assert err.value.status_code==422


def test_saved_key_is_write_only_disable_invalidates_and_history_prevents_identity_reuse(node):
    from fastapi import HTTPException
    from app.customer_health.routes import server_view
    from app.notifications.secrets import unseal
    factory,ids,sid=node
    with factory.begin() as db:
        service.poll(db,sid,transport=transport())
    with factory.begin() as db:
        # No binding is needed for source-history identity protection.
        with pytest.raises(HTTPException) as exc:
            configure(sid,ServerInput(name='Reused history',origin='https://second.example.invalid',api_key='replacement'),db,db.get(User,ids['user']))
        assert exc.value.status_code==422
    with factory.begin() as db:
        result=configure(sid,ServerInput(name='Disabled recorded shaper',origin='https://shaper.example.invalid',contract_profile=node_api.PROFILE,api_key='rotated-synthetic-only',retention_days=365),db,db.get(User,ids['user']))
        assert not result['enabled'] and not result['approved'] and result['last_success_at'] is None
        assert 'rotated-synthetic-only' not in str(result)
    with factory.begin() as db:
        server=db.get(HealthServer,sid)
        assert unseal(settings.notifications_vault_key_file,server.credential)=='rotated-synthetic-only'
        assert telemetry.freshness(server)=='stale_or_unavailable'
        assert 'credential' not in server_view(server)
        assert db.scalar(select(func.count()).select_from(HealthSample).where(HealthSample.server_id==sid))==1
        with pytest.raises(IntegrationFailure,match='disabled'):service.poll(db,sid,transport=transport())


def test_history_utc_buckets_ignore_database_session_timezone(node):
    from datetime import timezone
    factory,ids,sid=node
    with factory.begin() as db:
        stamp=(now()-timedelta(days=7)).replace(day=1,hour=0,minute=30,second=0,microsecond=0)
        db.add(HealthSample(server_id=sid,circuit_id='utc-boundary',observed_at=stamp,inventory_digest='a'*64,metrics={'throughput_mbps':{'down':5,'up':0}},evidence_kind='fixture'));db.flush()
        server=db.get(HealthServer,sid)
        reference=telemetry.history(db,server,circuit_id='utc-boundary',days=365,resolution='day')
        db.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
        changed=telemetry.history(db,server,circuit_id='utc-boundary',days=365,resolution='day')
        assert changed['samples'][0]['at']==reference['samples'][0]['at']
        assert changed['samples'][0]['at'].utcoffset()==timedelta(0)
        assert changed['samples'][0]['at'].astimezone(timezone.utc)==stamp.replace(hour=0,minute=0)
