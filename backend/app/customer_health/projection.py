"""Set-based canonical service health. Observed checks are not service guarantees."""
from datetime import timedelta
from sqlalchemy import select, func, and_, or_, case, literal, text
from app.core.config import settings
from app.models.entities import Device, Site, Sector, MonitoringAlert, MonitoringJob, TelemetrySample, Integration, IntegrationBinding
from app.customers.models import CustomerService as S, CustomerAccount as A, IncidentCustomer
from app.customers.evidence import confirmed_impact
from app.customer_support.models import Ticket
from app.down_detector.models import OutageEpisode
from .models import HealthBinding as B, HealthSample as T, HealthServer as H

ATTENTION = ('shared_outage','equipment_offline','intermittent','degraded','performance_review')
SCOPE = 'Recorded equipment, durable telemetry and approved impact checks; not end-to-end service certification'


def performance_alert(at):
    latest=select(T.id).where(T.server_id==B.server_id,T.circuit_id==B.circuit_id).order_by(T.observed_at.desc()).limit(1).correlate(B).scalar_subquery()
    rules=[]
    for leg in ('down','up'):
        utilization=T.metrics['utilization_percent'][leg].as_float()
        rtt=T.metrics['rtt_p50_ms'][leg].as_float()
        retransmits=T.metrics['tcp_retransmits'][leg].as_float()
        packets=T.metrics['tcp_packets'][leg].as_float()
        parent=T.metrics['parent_utilization_percent'][leg].as_float()
        rules.extend([utilization>=90,and_(rtt>=100,utilization>=50),and_(packets>0,retransmits>=packets*.05),and_(parent>=90,utilization>=50)])
    return select(B.id).join(H,H.id==B.server_id).join(T,T.id==latest).where(
        B.service_id==S.id,H.enabled.is_(True),H.approved.is_(True),H.status=='connected',
        T.inventory_digest==B.inventory_digest,T.observed_at<=at,
        T.observed_at>=at-func.make_interval(0,0,0,0,0,0,H.stale_seconds),
        or_(T.metrics['activity_age_seconds'].as_float().is_(None),T.metrics['activity_age_seconds'].as_float()<=H.stale_seconds),
        or_(*rules)).correlate(S).exists()


def statement(at,site_id=None,device_id=None):
    cutoff=at-timedelta(seconds=settings.customer_support_source_max_age_seconds)
    from app.customers.powercode_health import association_current
    current=and_(S.mapping_state=='verified',S.last_synced_at>=cutoff,S.last_synced_at<=at,A.last_synced_at>=cutoff,A.last_synced_at<=at,association_current(S,A,at))
    associated=and_(Device.id.is_not(None),Device.wisp_site_id==S.site_id)
    durable_polls=select(MonitoringJob.device_id.label('device_id'),func.max(MonitoringJob.last_valid_sample_at).label('observed_at')).where(MonitoringJob.enabled.is_(True),MonitoringJob.last_error.is_(None),MonitoringJob.last_success_at>=at-timedelta(seconds=300),MonitoringJob.last_success_at<=at,MonitoringJob.last_valid_sample_at>=at-timedelta(seconds=300),MonitoringJob.last_valid_sample_at<=at).group_by(MonitoringJob.device_id)
    # UISP bulk observations do not create native per-device scheduler jobs.
    # Only the timestamp-preserving collector, current source and canonical
    # binding can supply this additional evidence. It establishes retained
    # telemetry, never healthy reachability or end-to-end service availability.
    uisp_polls=select(TelemetrySample.device_id.label('device_id'),func.max(TelemetrySample.sampled_at).label('observed_at')).join(Device,Device.id==TelemetrySample.device_id).join(IntegrationBinding,and_(IntegrationBinding.device_id==Device.id,IntegrationBinding.kind=='device',IntegrationBinding.integration==Device.source,IntegrationBinding.external_id==Device.external_id)).join(Integration,Integration.name==Device.source).where(
        Device.enabled.is_(True),or_(Device.source=='uisp',Device.source.like('uisp:%')),
        Integration.status.in_(['connected','degraded']),Integration.last_sync_at>=at-timedelta(seconds=300),Integration.last_sync_at<=at,
        IntegrationBinding.received_at>=at-timedelta(seconds=300),IntegrationBinding.received_at<=at,
        IntegrationBinding.observed_at>=at-timedelta(seconds=300),IntegrationBinding.observed_at<=at,
        TelemetrySample.sampled_at>=at-timedelta(seconds=300),TelemetrySample.sampled_at<=at,
        TelemetrySample.raw_data['uisp_observation_v1']['source'].as_string()==Device.source,
    ).group_by(TelemetrySample.device_id)
    observations=durable_polls.union_all(uisp_polls).subquery()
    polls=select(observations.c.device_id,func.max(observations.c.observed_at).label('observed_at')).group_by(observations.c.device_id).subquery()
    device_current=and_(associated,Device.monitor_last_checked_at>=at-timedelta(seconds=300),Device.monitor_last_checked_at<=at)
    alert_base=select(MonitoringAlert.id).where(MonitoringAlert.device_id==Device.id,MonitoringAlert.state=='active',MonitoringAlert.category.in_(['rf','hardware','ethernet']),MonitoringAlert.updated_at>=at-timedelta(seconds=300),MonitoringAlert.updated_at<=at)
    active=alert_base.correlate(Device).exists()
    recurring=alert_base.where(MonitoringAlert.episode>1,MonitoringAlert.rule.in_(['wireless_outage','ethernet_failure','carrier_failure'])).correlate(Device).exists()
    incident=select(OutageEpisode.incident_id).join(IncidentCustomer,IncidentCustomer.incident_id==OutageEpisode.incident_id).where(confirmed_impact(S.id,at),OutageEpisode.status=='active',OutageEpisode.confirmed_at<=at).order_by(OutageEpisode.confirmed_at.desc()).limit(1).correlate(S).scalar_subquery()
    state=case((S.status=='unknown',literal('unknown')),(S.status!='active',literal('not_active')),(~current,literal('unknown')),
        (incident.is_not(None),literal('shared_outage')),
        (and_(device_current,Device.monitor_status.in_(['down','offline'])),literal('equipment_offline')),
        (and_(associated,recurring),literal('intermittent')),
        (or_(and_(associated,active),and_(device_current,Device.monitor_status=='degraded')),literal('degraded')),
        (performance_alert(at),literal('performance_review')),
        (and_(device_current,Device.monitor_status.in_(['up','online'])),literal('observed_up')),
        (and_(associated,polls.c.observed_at.is_not(None)),literal('telemetry_observed')),
        else_=literal('unknown'))
    ticket=select(Ticket.reference).where(Ticket.service_id==S.id,Ticket.closed_at.is_(None)).order_by(Ticket.created_at.desc()).limit(1).correlate(S).scalar_subquery()
    query=select(S,Site,Device,case((and_(current,S.status=='active'),incident),else_=None).label('incident'),Sector.device_id.label('ap_id'),current.label('source_current'),device_current.label('device_current'),state.label('health_state'),ticket.label('ticket'),polls.c.observed_at.label('telemetry_at')).join(A,A.id==S.customer_id).outerjoin(Site,Site.id==S.site_id).outerjoin(Device,Device.id==S.device_id).outerjoin(polls,polls.c.device_id==Device.id).outerjoin(Sector,and_(Sector.id==S.sector_id,Sector.site_id==S.site_id)).where(S.source_deleted_at.is_(None),A.source_deleted_at.is_(None))
    if site_id is not None:query=query.where(S.site_id==site_id)
    if device_id is not None:query=query.where(or_(S.device_id==device_id,Sector.device_id==device_id))
    return query,state


def fleet(db,*,at,offset=0,limit=50,site_id=None,device_id=None,attention_only=False):
    if not 0<=offset<=100000 or not 1<=limit<=100:raise ValueError('Bounded service page required')
    if db.get_bind().dialect.name=='postgresql':db.execute(text("SET LOCAL statement_timeout='5000ms'"))
    query,state=statement(at,site_id,device_id)
    if attention_only:query=query.where(state.in_(ATTENTION))
    rows=db.execute(query.order_by(S.id).offset(offset).limit(limit)).all()
    from .service import evidence_batch
    metrics=evidence_batch(db,[r[0].id for r in rows],at=at) if rows else {}
    result=[]
    for s,site,device,incident_id,ap_id,source_current,device_current,state,ticket,telemetry_at in rows:
        result.append({'service_id':s.id,'customer_id':s.customer_id,'service_status':s.status,
            'source_freshness':'current' if source_current else 'stale','plan':s.plan,'mapping_state':s.mapping_state,
            'site_id':s.site_id,'site_name':site.name if site else None,'latitude':site.latitude if site else None,'longitude':site.longitude if site else None,
            'map_location_kind':'documented_tower_not_customer_address','device_id':s.device_id,'access_point_id':ap_id if s.mapping_state=='verified' else None,'sector_id':s.sector_id,
            'device_status':device.monitor_status if device and device_current and source_current else 'unavailable',
            'confirmed_incident_id':incident_id,'existing_ticket':ticket,
            'health':{'state':state,'scope':SCOPE,'observed_at':telemetry_at.isoformat() if telemetry_at else device.monitor_last_checked_at.isoformat() if device and device.monitor_last_checked_at else None},
            'libreqos':metrics.get(s.id,[])})
    return result


def summary(db,*,at,site_id=None,device_id=None):
    if db.get_bind().dialect.name=='postgresql':db.execute(text("SET LOCAL statement_timeout='5000ms'"))
    query,state=statement(at,site_id,device_id)
    active=query.where(S.status=='active')
    totals=db.execute(active.with_only_columns(func.count(S.id),func.count(func.distinct(S.customer_id)))).one()
    states=dict(db.execute(active.with_only_columns(state,func.count(S.id)).group_by(state)).all())
    if sum(states.values())!=totals[0]:raise ValueError('Canonical service totals failed reconciliation')
    return {'active_services':totals[0],'active_customers':totals[1],'service_states':states,
        'services_requiring_attention':sum(states.get(k,0) for k in ATTENTION),
        'scope':SCOPE,'at':at.isoformat(),'counts_reconciled':True,'customer_counts_are_distinct':True}
