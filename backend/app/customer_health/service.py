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
from . import node_api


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
    retry_interval=min(3600,server.interval_seconds*2**min(server.consecutive_failures or 0,4)) if server.contract_profile==node_api.PROFILE else server.interval_seconds
    if server.last_attempt_at and (at-utc(server.last_attempt_at)).total_seconds()<retry_interval:
        raise IntegrationFailure('overlap_skipped')
    server.last_attempt_at=at
    try:
        bindings=list(db.scalars(select(HealthBinding).where(HealthBinding.server_id==server_id).limit(server.reviewed_circuit_cap+1)))
        if len(bindings)>server.reviewed_circuit_cap:
            raise IntegrationFailure('limit_exceeded')
        collector=node_api.snapshot if server.contract_profile==node_api.PROFILE else snapshot
        if server.contract_profile not in ('v3_0_10',node_api.PROFILE):raise IntegrationFailure('unsupported')
        data=collector(server.origin,settings.libreqos_allowed_origins.split(','),unseal(settings.notifications_vault_key_file,server.credential),server.reviewed_circuit_cap,transport=transport)
        canonical=db.execute(select(CustomerService.id,Device.ip_address).join(Device,Device.id==CustomerService.device_id).where(CustomerService.source_deleted_at.is_(None),CustomerService.mapping_state=='verified').order_by(CustomerService.id).limit(10000)).all()
        services=[{'service_id':sid,'ips':[ip]} for sid,ip in canonical if ip]
        proposals=node_api.proposals(data['rollups'],services) if 'rollups' in data else address_candidates(data['devices'],services)
        count=0
        native_node=server.contract_profile==node_api.PROFILE
        old_inventory=server.queue_totals.get('inventory',{}) if native_node else {}
        known_ids=set(old_inventory)|set(data['identities'])|{b.circuit_id for b in bindings}
        if len(known_ids)>10000:raise IntegrationFailure('limit_exceeded')
        by_circuit={b.circuit_id:b for b in bindings}
        candidates={r['circuit_id']:r for r in proposals}
        for key in sorted(known_ids if native_node else by_circuit):
            binding=by_circuit.get(key)
            digest=data['identities'].get(key,old_inventory.get(key,binding.inventory_digest if binding else '0'*64))
            metrics=data['metrics'].get(key)
            if binding and digest!=binding.inventory_digest:
                metrics={'availability':'mapping_review_required'}
            if metrics is None:
                metrics={'availability':'unavailable_or_idle'}
            if native_node:metrics=metrics|{'association_proposal':candidates.get(key,{'status':'unmatched','candidate_service_ids':[],'automatic_binding':False})}
            db.add(HealthSample(server_id=server_id,circuit_id=key,observed_at=at,inventory_digest=digest,metrics=metrics,evidence_kind='fixture' if transport else 'native_read'))
            count+=1
        server.version=data['version'];server.circuit_count=len(data['identities'])
        server.status='connected';server.last_error=None;server.last_success_at=at;server.consecutive_failures=0
        if native_node:data['global_queues']['inventory']={key:data['identities'].get(key,old_inventory.get(key,by_circuit[key].inventory_digest if key in by_circuit else '0'*64)) for key in sorted(known_ids)}
        server.queue_totals=data['global_queues']
        # The current registry belongs to the server identity; do not duplicate
        # every circuit digest into each historical network observation.
        history_metrics={k:v for k,v in data['global_queues'].items() if k!='inventory'}
        db.add(HealthServerSample(server_id=server_id,observed_at=at,metrics=history_metrics,evidence_kind='fixture' if transport else 'native_read'))
        db.add(AuditLog(action='customer_health.read_poll',entity_type='health_server',entity_id=str(server.id),details={'samples':count,'read_only':True,'fixture':transport is not None}))
        db.flush()
        from .telemetry import server_projection
        return {'status':server.status,'samples':count,'identities':dict(list(data['identities'].items())[:100]) if native_node else data['identities'],'global_queues':server_projection(data['global_queues']),'association_proposals':proposals[:100] if native_node else proposals,'proposal_preview_limit':100 if native_node else None}
    except (IntegrationFailure,ValueError,OSError) as error:
        code=error.code if isinstance(error,IntegrationFailure) else 'configuration_invalid'
        server.status='error';server.last_error=code;server.consecutive_failures=min(10,(server.consecutive_failures or 0)+1);db.flush()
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
        parent=(metrics.get('parent_utilization_percent') or {}).get(leg)
        if parent is not None and parent>=90 and utilization is not None and utilization>=50:
            output.append({'pattern':'logical_parent_capacity_pressure','direction':leg,'classification':'suspected','evidence':{'utilization_percent':parent,'scope':'logical_node_not_confirmed_tower'}})
    return output


def evidence_batch(db,service_ids,*,at=None):
    at=at or now()
    cutoff=at-timedelta(seconds=settings.customer_support_source_max_age_seconds)
    from app.customers.powercode_health import association_current as native_association_current
    association_current=and_(CustomerService.mapping_state=='verified',CustomerService.source_deleted_at.is_(None),CustomerAccount.source_deleted_at.is_(None),CustomerService.last_synced_at>=cutoff,CustomerService.last_synced_at<=at,CustomerAccount.last_synced_at>=cutoff,CustomerAccount.last_synced_at<=at,native_association_current(CustomerService,CustomerAccount,at))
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
    rows=evidence(db,service_id,at=at)
    result=safe_projection(rows)
    from app.customers.powercode_health import profile as powercode_profile
    source=powercode_profile(db,service_id,rows,at=at)
    if source['status']=='current' and any(f.get('evidence_kind')=='native_read' for f in source['findings']):
        result['performance_review_recommended']=True
    return result


def safe_projection(rows):
    current=[r for r in rows if r['freshness']=='current' and r['evidence_kind']=='native_read' and not r['metrics'].get('availability') and any(v is not None for k in ('throughput_mbps','rtt_p50_ms') for v in r['metrics'].get(k,{}).values())]
    # Not raw customer traffic, infrastructure names, circuit IDs or IPs.
    return {'evidence_status':'current' if current else 'unavailable','performance_review_recommended':any(r['findings'] for r in current),'restoration_estimate':None}


def fleet(db,*,offset=0,limit=50,site_id=None,device_id=None,attention_only=False,at=None):
    from .projection import fleet as project
    return project(db,offset=offset,limit=limit,site_id=site_id,device_id=device_id,attention_only=attention_only,at=at or now())


def summary(db,*,site_id=None,device_id=None,at=None):
    from .projection import summary as summarize
    return summarize(db,site_id=site_id,device_id=device_id,at=at or now())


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
    at=at or now()
    policies=list(db.execute(select(HealthServer.id,HealthServer.retention_days).order_by(HealthServer.id).limit(101)))
    if len(policies)>100:raise RuntimeError('Private health retention registry exceeds the bounded review limit')
    if not policies:return 0
    def expired(model):return or_(*(and_(model.server_id==sid,model.observed_at<at-timedelta(days=days)) for sid,days in policies))
    ids=select(HealthSample.id).where(expired(HealthSample)).order_by(HealthSample.observed_at,HealthSample.id).limit(1000)
    count=db.execute(delete(HealthSample).where(HealthSample.id.in_(ids))).rowcount
    server_ids=select(HealthServerSample.id).where(expired(HealthServerSample)).order_by(HealthServerSample.observed_at,HealthServerSample.id).limit(1000)
    return count+db.execute(delete(HealthServerSample).where(HealthServerSample.id.in_(server_ids))).rowcount
