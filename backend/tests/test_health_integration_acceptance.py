"""Customer-level evidence must respect canonical impact classifications."""
from datetime import timedelta
from uuid import uuid4
import pytest
from app.models.entities import Incident
from app.customers.models import IncidentCustomer, CustomerAccount
from app.down_detector.models import OutageState, OutageEpisode
from app.customer_support import diagnostics
from app.customer_health import service
from app.customer_health.models import now
from test_support_conversations import context, pg_database


def episode(db,ids,classification,at):
    incident=Incident(title='Synthetic redundant path acceptance',site_id=ids['site'])
    db.add(incident);db.flush()
    key='link:'+uuid4().hex
    db.add(OutageState(key=key,kind='link',target_id=1,site_id=ids['site'],first_seen=at,last_seen=at,state='down',classification='synthetic'))
    db.flush()
    db.add(OutageEpisode(key=key,incident_id=incident.id,classification='synthetic',confidence='recorded',started_at=at,confirmed_at=at,evidence={}))
    db.add(IncidentCustomer(incident_id=incident.id,service_id=ids['service'],classification=classification,evidence={'reason':'remaining_recorded_path' if classification=='not_affected' else 'synthetic'},evaluated_at=at))
    db.flush();return incident.id


@pytest.mark.parametrize('classification',['not_affected','unknown','probable','affected'])
def test_nonconfirmed_association_never_becomes_customer_outage(context,classification):
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        episode(db,ids,classification,at)
        safe,private=diagnostics.collect(db,ids['customer'],ids['service'],at=at)
        assert safe['known_outage'] is False
        row=service.fleet(db,site_id=ids['site'])[0]
        assert row['confirmed_incident_id'] is None
        assert service.fleet(db,site_id=ids['site'],attention_only=True)==[]


def test_confirmed_association_expires_and_canonical_account_expiry_wins(context):
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        ident=episode(db,ids,'confirmed',at)
        assert diagnostics.collect(db,ids['customer'],ids['service'],at=at)[0]['known_outage']
        assert service.fleet(db,site_id=ids['site'])[0]['confirmed_incident_id']==ident
        db.get(CustomerAccount,ids['customer']).last_synced_at=at-timedelta(days=100)
        db.flush()
        assert service.fleet(db,site_id=ids['site'])[0]['confirmed_incident_id'] is None


@pytest.mark.parametrize('status,age,expected',[('up',0,'observed_up'),('offline',0,'equipment_offline'),('degraded',0,'degraded'),('unknown',0,'unknown'),('up',601,'unknown'),('up',-61,'unknown')])
def test_equipment_freshness_is_not_missing_data_health(context,status,age,expected):
    from app.models.entities import Device
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        d=db.get(Device,ids['device']);d.monitor_status=status;d.monitor_last_checked_at=at-timedelta(seconds=age);db.flush()
        row=service.fleet(db,site_id=ids['site'],at=at)[0]
        assert row['health']['state']==expected
        assert 'not end-to-end' in row['health']['scope']
        assert bool(service.fleet(db,site_id=ids['site'],attention_only=True,at=at))==(expected in {'equipment_offline','degraded'})


def test_degradation_intermittency_and_recovery_reuse_monitoring_alerts(context):
    from app.models.entities import MonitoringAlert
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        alert=MonitoringAlert(device_id=ids['device'],series='radio',rule='low_signal',state='active',category='rf',severity='warning',first_seen_at=at,updated_at=at,evidence={})
        db.add(alert);db.flush()
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='degraded'
        alert.rule='wireless_outage';alert.episode=2;db.flush()
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='intermittent'
        alert.state='cleared';alert.cleared_at=at;db.flush()
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='observed_up'


def test_account_and_service_totals_reconcile_without_double_count(context):
    from app.customers.models import CustomerService
    from sqlalchemy import event
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        for status in ['active','suspended']:
            db.add(CustomerService(external_id=uuid4().hex,customer_id=ids['customer'],status=status,service_type='wireless',mapping_state='unknown',site_id=ids['site'],source_updated_at=at,last_synced_at=at))
        db.flush();queries=[]
        def record(conn,cursor,sql,*args):
            if sql.lstrip().upper().startswith('SELECT'):queries.append(sql)
        event.listen(db.bind,'before_cursor_execute',record)
        try:report=service.summary(db,site_id=ids['site'],at=at)
        finally:event.remove(db.bind,'before_cursor_execute',record)
        assert len(queries)==2
        assert report['active_services']==2 and report['active_customers']==1
        assert report['service_states']=={'observed_up':1,'unknown':1}
        assert report['counts_reconciled']
        db.get(CustomerAccount,ids['customer']).source_deleted_at=at;db.flush()
        assert service.summary(db,site_id=ids['site'],at=at)['active_customers']==0


def test_canonical_confirmed_ticket_is_reused_by_health(context):
    from app.customer_support.models import Conversation,Ticket
    from app.customer_support.engine import ticket
    from app.customer_support.contracts import Message
    from sqlalchemy import select,func
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        c=db.get(Conversation,ids['conversation']);c.customer_id=ids['customer'];c.service_id=ids['service'];c.verified_at=at
        safe,private=diagnostics.collect(db,ids['customer'],ids['service'],at=at)
        request=Message(request_key=uuid4(),topic='Slow speeds',text='Synthetic confirmed human request',confirm_ticket=True)
        reference=ticket(db,c,request,safe,private)
        assert ticket(db,c,request,safe,private)==reference
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['existing_ticket']==reference
        assert service.ticket_preparation(db,ids['service'])['existing_ticket']==reference
        assert db.scalar(select(func.count()).select_from(Ticket).where(Ticket.service_id==ids['service']))==1


@pytest.mark.parametrize('count',[500,1000,2500])
def test_canonical_totals_and_pages_at_mapping_capacity(context,count):
    """Database capacity diagnostic, not concurrent monitoring acceptance."""
    import time
    from app.customers.models import CustomerService
    from sqlalchemy import event
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        accounts=[CustomerAccount(external_id=uuid4().hex,name='Synthetic capacity account',source_updated_at=at,last_synced_at=at) for _ in range(count-1)]
        db.add_all(accounts);db.flush()
        db.add_all([CustomerService(external_id=uuid4().hex,customer_id=a.id,status='active',service_type='wireless',mapping_state='unknown',site_id=ids['site'],source_updated_at=at,last_synced_at=at) for a in accounts]);db.flush()
        queries=[]
        def record(conn,cursor,sql,*args):
            if sql.lstrip().upper().startswith('SELECT'):queries.append(sql)
        event.listen(db.bind,'before_cursor_execute',record);started=time.perf_counter()
        try:
            report=service.summary(db,site_id=ids['site'],at=at)
            rows=service.fleet(db,site_id=ids['site'],limit=50,at=at)
        finally:event.remove(db.bind,'before_cursor_execute',record)
        assert report['active_services']==count and report['active_customers']==count
        assert sum(report['service_states'].values())==count and report['service_states']['unknown']==count-1
        assert len(rows)==50 and len(queries)==4
        import json
        print(json.dumps({'canonical_customer_mappings':count,'summary_and_page_seconds':time.perf_counter()-started,'selects':len(queries),'scope':'isolated PostgreSQL correctness/capacity, not concurrent monitoring qualification'}))


def test_fresh_rf_rule_is_not_hidden_by_missing_legacy_ping(context):
    from app.models.entities import Device,MonitoringAlert
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        d=db.get(Device,ids['device']);d.monitor_status='unknown';d.monitor_last_checked_at=None
        db.add(MonitoringAlert(device_id=d.id,series='radio',rule='low_signal',state='active',category='rf',severity='warning',first_seen_at=at,updated_at=at,evidence={}))
        db.flush()
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='degraded'


def test_durable_validated_poll_does_not_depend_on_legacy_ping(context):
    from app.models.entities import Device,MonitoringJob
    factory,ids,_=context;at=now()
    with factory.begin() as db:
        d=db.get(Device,ids['device']);d.monitor_status='unknown';d.monitor_last_checked_at=None
        job=MonitoringJob(key='synthetic:'+str(d.id),device_id=d.id,kind='synthetic',enabled=True,last_success_at=at,last_valid_sample_at=at)
        db.add(job);db.flush()
        row=service.fleet(db,site_id=ids['site'],at=at)[0]
        assert row['health']['state']=='telemetry_observed'
        assert row['device_status']=='unavailable'
        job.last_error='collector_failed';db.flush()
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='unknown'
        job.last_error=None
        for stamp in [at-timedelta(seconds=601),at+timedelta(seconds=61)]:
            job.last_valid_sample_at=stamp;db.flush()
            assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='unknown'
        job.last_valid_sample_at=at;job.enabled=False;db.flush()
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='unknown'
        job.enabled=True;d.wisp_site_id=None;db.flush()
        assert service.fleet(db,site_id=ids['site'],at=at)[0]['health']['state']=='unknown'
