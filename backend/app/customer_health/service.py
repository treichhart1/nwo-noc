"""Bounded, private projections and explicit read-only collection."""
from datetime import timedelta, timezone
from sqlalchemy import select, text, delete, func, or_, and_
from app.core.config import settings
from app.models.entities import AuditLog, Site, Device, Sector
from app.customers.models import CustomerService, CustomerAccount, IncidentCustomer
from app.down_detector.models import OutageEpisode
from app.notifications.secrets import unseal
from app.integrations.read_only import IntegrationFailure
from .models import HealthServer, HealthBinding, HealthSample, HealthServerSample, now
from .libreqos import snapshot,address_candidates


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def poll(db,server_id,*,transport=None,at=None):
    at=at or now()
    if db.get_bind().dialect.name=='postgresql':
        if not db.scalar(text('SELECT pg_try_advisory_xact_lock(139001,:id)'),{'id':server_id}):
            raise IntegrationFailure('overlap_skipped')
        db.execute(text("SET LOCAL statement_timeout='5000ms'"))
    server=db.scalar(select(HealthServer).where(HealthServer.id==server_id).with_for_update())
    if not server:
        raise LookupError('Server unavailable')
    if not server.enabled or not server.approved or not settings.libreqos_enabled or not settings.integrations_admin_approved or (settings.offline_mode and transport is None):
        raise IntegrationFailure('disabled')
    if server.last_attempt_at and (at-utc(server.last_attempt_at)).total_seconds()<server.interval_seconds:
        raise IntegrationFailure('overlap_skipped')
    server.last_attempt_at=at
    try:
        bindings=list(db.scalars(select(HealthBinding).where(HealthBinding.server_id==server_id).limit(server.reviewed_circuit_cap+1)))
        if len(bindings)>server.reviewed_circuit_cap:
            raise IntegrationFailure('limit_exceeded')
        data=snapshot(server.origin,settings.libreqos_allowed_origins.split(','),unseal(settings.notifications_vault_key_file,server.credential),server.reviewed_circuit_cap,transport=transport)
        canonical=db.execute(select(CustomerService.id,Device.ip_address).join(Device,Device.id==CustomerService.device_id).where(CustomerService.source_deleted_at.is_(None),CustomerService.mapping_state=='verified').order_by(CustomerService.id).limit(10000)).all()
        proposals=address_candidates(data['devices'],[{'service_id':sid,'ips':[ip]} for sid,ip in canonical if ip])
        count=0
        for binding in bindings:
            digest=data['identities'].get(binding.circuit_id,'0'*64)
            metrics=data['metrics'].get(binding.circuit_id)
            if digest!=binding.inventory_digest:
                metrics={'availability':'mapping_review_required'}
            if metrics is None:
                metrics={'availability':'unavailable_or_idle'}
            db.add(HealthSample(server_id=server_id,circuit_id=binding.circuit_id,observed_at=at,inventory_digest=digest,metrics=metrics,evidence_kind='fixture' if transport else 'native_read'))
            count+=1
        server.version=data['version'];server.circuit_count=len(data['identities'])
        server.status='connected';server.last_error=None;server.last_success_at=at
        server.queue_totals=data['global_queues']
        db.add(HealthServerSample(server_id=server_id,observed_at=at,metrics=data['global_queues'],evidence_kind='fixture' if transport else 'native_read'))
        db.add(AuditLog(action='customer_health.read_poll',entity_type='health_server',entity_id=str(server.id),details={'samples':count,'read_only':True,'fixture':transport is not None}))
        db.flush()
        return {'status':server.status,'samples':count,'identities':data['identities'],'global_queues':data['global_queues'],'association_proposals':proposals}
    except (IntegrationFailure,ValueError,OSError) as error:
        code=error.code if isinstance(error,IntegrationFailure) else 'configuration_invalid'
        server.status='error';server.last_error=code;db.flush()
        db.add(AuditLog(action='customer_health.read_poll_failure',entity_type='health_server',entity_id=str(server_id),details={'code':code,'read_only':True}))
        return {'status':'error','error':code,'samples':0}


def findings(metrics,fresh):
    if not fresh or metrics.get('availability'):
        return []
    output=[]
    for leg in ('down','up'):
        utilization=metrics.get('utilization_percent',{}).get(leg)
        rtt=metrics.get('rtt_p50_ms',{}).get(leg)
        retransmits=metrics.get('tcp_retransmits',{}).get(leg)
        packets=metrics.get('tcp_packets',{}).get(leg)
        if utilization is not None and utilization>=90:
            output.append({'pattern':'plan_saturation','direction':leg,'classification':'suspected','evidence':{'utilization_percent':utilization}})
        if rtt is not None and rtt>=100 and utilization is not None and utilization>=50:
            output.append({'pattern':'latency_under_load','direction':leg,'classification':'suspected','evidence':{'rtt_p50_ms':rtt,'utilization_percent':utilization}})
        if retransmits is not None and packets and retransmits/packets>=.05:
            output.append({'pattern':'retransmissions_observed','direction':leg,'classification':'suspected','evidence':{'retransmits':retransmits,'packets':packets}})
    return output


def evidence_batch(db,service_ids,*,at=None):
    at=at or now()
    cutoff=at-timedelta(seconds=settings.customer_support_source_max_age_seconds)
    association_current=and_(CustomerService.mapping_state=='verified',CustomerService.source_deleted_at.is_(None),CustomerAccount.source_deleted_at.is_(None),CustomerService.last_synced_at>=cutoff,CustomerService.last_synced_at<=at,CustomerAccount.last_synced_at>=cutoff,CustomerAccount.last_synced_at<=at)
    latest=select(HealthSample.id).where(HealthSample.server_id==HealthBinding.server_id,HealthSample.circuit_id==HealthBinding.circuit_id).order_by(HealthSample.observed_at.desc()).limit(1).correlate(HealthBinding).scalar_subquery()
    rows=db.execute(select(HealthBinding,HealthServer,HealthSample,association_current.label('association_current')).join(HealthServer,HealthBinding.server_id==HealthServer.id).join(CustomerService,CustomerService.id==HealthBinding.service_id).join(CustomerAccount,CustomerAccount.id==CustomerService.customer_id).outerjoin(HealthSample,HealthSample.id==latest).where(HealthBinding.service_id.in_(service_ids)).order_by(HealthBinding.id).limit(1000)).all()
    output={}
    for binding,server,sample,association_current in rows:
        fresh=bool(association_current and sample and server.enabled and server.approved and server.status=='connected' and sample.inventory_digest==binding.inventory_digest and 0<=(at-utc(sample.observed_at)).total_seconds()<=server.stale_seconds)
        if sample and sample.metrics.get('activity_age_seconds') is not None and sample.metrics['activity_age_seconds']>server.stale_seconds:
            fresh=False
        output.setdefault(binding.service_id,[]).append({'server_id':server.id,'server_name':server.name,'circuit_id':binding.circuit_id,'freshness':'current' if fresh else 'stale_or_unavailable','observed_at':sample.observed_at.isoformat() if sample else None,'metrics':sample.metrics if sample else {},'findings':findings(sample.metrics,fresh) if sample else [],'evidence_kind':sample.evidence_kind if sample else 'unavailable'})
    return output


def evidence(db,service_id,*,at=None):
    return evidence_batch(db,[service_id],at=at).get(service_id,[])


def safe_support(db,service_id,*,at=None):
    return safe_projection(evidence(db,service_id,at=at))


def safe_projection(rows):
    current=[r for r in rows if r['freshness']=='current' and r['evidence_kind']=='native_read' and not r['metrics'].get('availability') and any(v is not None for k in ('throughput_mbps','rtt_p50_ms') for v in r['metrics'].get(k,{}).values())]
    # Not raw customer traffic, infrastructure names, circuit IDs or IPs.
    return {'evidence_status':'current' if current else 'unavailable','performance_review_recommended':any(r['findings'] for r in current),'restoration_estimate':None}


def fleet(db,*,offset=0,limit=50,site_id=None,device_id=None,attention_only=False):
    at=now()
    if db.get_bind().dialect.name=='postgresql':
        db.execute(text("SET LOCAL statement_timeout='5000ms'"))
    outage=select(OutageEpisode.incident_id).join(IncidentCustomer,IncidentCustomer.incident_id==OutageEpisode.incident_id).where(IncidentCustomer.service_id==CustomerService.id,IncidentCustomer.evaluated_at>=at-timedelta(minutes=15),OutageEpisode.status=='active',OutageEpisode.confirmed_at<=at).order_by(OutageEpisode.confirmed_at.desc()).limit(1).correlate(CustomerService).scalar_subquery()
    query=select(CustomerService,Site,Device,outage.label('incident_id'),Sector.device_id.label('access_point_id')).join(CustomerAccount,CustomerAccount.id==CustomerService.customer_id).outerjoin(Site,Site.id==CustomerService.site_id).outerjoin(Device,Device.id==CustomerService.device_id).outerjoin(Sector,and_(Sector.id==CustomerService.sector_id,Sector.site_id==CustomerService.site_id)).where(CustomerService.source_deleted_at.is_(None),CustomerAccount.source_deleted_at.is_(None))
    if site_id is not None:
        query=query.where(CustomerService.site_id==site_id)
    if device_id is not None:
        query=query.where(or_(CustomerService.device_id==device_id,Sector.device_id==device_id))
    if attention_only:
        cutoff=at-timedelta(seconds=settings.customer_support_source_max_age_seconds)
        query=query.where(CustomerService.mapping_state=='verified',CustomerService.last_synced_at>=cutoff,CustomerService.last_synced_at<=at,CustomerAccount.last_synced_at>=cutoff,CustomerAccount.last_synced_at<=at)
        latest=select(HealthSample.id).where(HealthSample.server_id==HealthBinding.server_id,HealthSample.circuit_id==HealthBinding.circuit_id).order_by(HealthSample.observed_at.desc()).limit(1).correlate(HealthBinding).scalar_subquery()
        rules=[]
        for leg in ('down','up'):
            utilization=HealthSample.metrics['utilization_percent'][leg].as_float()
            rtt=HealthSample.metrics['rtt_p50_ms'][leg].as_float()
            retransmits=HealthSample.metrics['tcp_retransmits'][leg].as_float()
            packets=HealthSample.metrics['tcp_packets'][leg].as_float()
            rules.extend([utilization>=90,and_(rtt>=100,utilization>=50),and_(packets>0,retransmits>=packets*.05)])
        active=select(HealthBinding.id).join(HealthServer,HealthServer.id==HealthBinding.server_id).join(HealthSample,HealthSample.id==latest).where(HealthBinding.service_id==CustomerService.id,HealthServer.enabled.is_(True),HealthServer.approved.is_(True),HealthServer.status=='connected',HealthSample.inventory_digest==HealthBinding.inventory_digest,HealthSample.observed_at<=at,HealthSample.observed_at>=at-func.make_interval(0,0,0,0,0,0,HealthServer.stale_seconds),or_(HealthSample.metrics['activity_age_seconds'].as_float().is_(None),HealthSample.metrics['activity_age_seconds'].as_float()<=HealthServer.stale_seconds),or_(*rules)).correlate(CustomerService).exists()
        query=query.where(or_(outage.is_not(None),active))
    rows=db.execute(query.order_by(CustomerService.id).offset(offset).limit(limit)).all()
    metrics=evidence_batch(db,[r[0].id for r in rows],at=at) if rows else {}
    result=[]
    for s,site,device,incident_id,access_point_id in rows:
        source_fresh=0<=(at-utc(s.last_synced_at)).total_seconds()<=settings.customer_support_source_max_age_seconds
        result.append({'service_id':s.id,'customer_id':s.customer_id,'service_status':s.status,'source_freshness':'current' if source_fresh else 'stale','plan':s.plan,'mapping_state':s.mapping_state,'site_id':s.site_id,'site_name':site.name if site else None,'latitude':site.latitude if site else None,'longitude':site.longitude if site else None,'map_location_kind':'documented_tower_not_customer_address','device_id':s.device_id,'access_point_id':access_point_id if s.mapping_state=='verified' else None,'sector_id':s.sector_id,'device_status':device.monitor_status if device else 'unavailable','confirmed_incident_id':incident_id if source_fresh and s.mapping_state=='verified' else None,'libreqos':metrics.get(s.id,[])})
    return result


def ticket_preparation(db,service_id):
    from app.customer_support.models import Ticket
    service=db.get(CustomerService,service_id)
    account=db.get(CustomerAccount,service.customer_id) if service else None
    at=now()
    if not service or not account or account.source_deleted_at or service.source_deleted_at or service.mapping_state!='verified' or not 0<=(at-utc(service.last_synced_at)).total_seconds()<=settings.customer_support_source_max_age_seconds or not 0<=(at-utc(account.last_synced_at)).total_seconds()<=settings.customer_support_source_max_age_seconds:
        raise ValueError('Verified canonical service required')
    rows=evidence(db,service_id)
    current=[r for r in rows if r['freshness']=='current']
    existing=db.scalar(select(Ticket.reference).where(Ticket.service_id==service_id,Ticket.closed_at.is_(None)).order_by(Ticket.created_at.desc()).limit(1))
    return {'service_id':service_id,'customer_id':service.customer_id,'existing_ticket':existing,'status':'existing_ticket' if existing else 'review_required','suggested_priority':'normal','findings':[f for r in current for f in r['findings']],'evidence_observed_at':[r['observed_at'] for r in current],'simulated_evidence':any(r['evidence_kind']=='fixture' for r in current),'operator_confirmation_required':True,'ticket_created':False,'equipment_changes_allowed':False}


def prune(db,*,at=None):
    if db.get_bind().dialect.name=='postgresql':
        db.execute(text("SET LOCAL statement_timeout='5000ms'"))
    ids=select(HealthSample.id).where(HealthSample.observed_at<(at or now())-timedelta(days=30)).order_by(HealthSample.observed_at,HealthSample.id).limit(1000)
    count=db.execute(delete(HealthSample).where(HealthSample.id.in_(ids))).rowcount
    server_ids=select(HealthServerSample.id).where(HealthServerSample.observed_at<(at or now())-timedelta(days=30)).order_by(HealthServerSample.observed_at,HealthServerSample.id).limit(1000)
    return count+db.execute(delete(HealthServerSample).where(HealthServerSample.id.in_(server_ids))).rowcount
