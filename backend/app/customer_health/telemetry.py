"""Private bounded views of existing committed HealthSample history. No network I/O."""
from datetime import timedelta,timezone
from sqlalchemy import select, literal, union_all, func, Float, cast
from .models import HealthSample,HealthServerSample,HealthBinding,now
from .service import utc


def server_projection(metrics):
    result={k:v for k,v in metrics.items() if k!='inventory'}
    network=dict(result.get('network') or {})
    if network:
        for key in ('nodes','stormguard','warnings'):
            if isinstance(network.get(key),list):
                values=network[key];network[key]=values[:50];network[key+'_record_count']=len(values)
        for key in ('capacity','retransmissions'):
            if isinstance(network.get(key),dict):
                network[key+'_record_counts']={kind:len(rows) for kind,rows in network[key].items()}
                network[key]={kind:rows[:50] for kind,rows in network[key].items()}
        result['network']=network
    return result


def scalar_projection(metrics):
    n=metrics.get('network') or {};traffic=n.get('traffic') or {}
    return {'drops':metrics.get('drops'),'ecn_marks':metrics.get('ecn_marks'),
        'shaped_mbps':traffic.get('shaped_mbps'),'unshaped_mbps':traffic.get('unshaped_mbps'),
        'total_mbps':traffic.get('total_mbps'),'unshaped_percent':traffic.get('derived_unshaped_percent'),
        'configured_circuits':(n.get('circuit_counts') or {}).get('configured'),
        'active_circuits':n.get('active_rollups'),'unknown_ip_count':(n.get('device_counts') or {}).get('unknown_ips')}


def freshness(server,at=None):
    at=at or now()
    return 'current' if server.enabled and server.approved and server.status=='connected' and server.last_success_at and 0<=(at-utc(server.last_success_at)).total_seconds()<=server.stale_seconds else 'stale_or_unavailable'


def circuits(db,server,offset,limit):
    inventory=server.queue_totals.get('inventory')
    if inventory is None:
        total=db.scalar(select(func.count()).select_from(HealthBinding).where(HealthBinding.server_id==server.id))
        ids=list(db.scalars(select(HealthBinding.circuit_id).where(HealthBinding.server_id==server.id).order_by(HealthBinding.circuit_id).offset(offset).limit(limit)))
    else:
        total=len(inventory);ids=sorted(inventory)[offset:offset+limit]
    if not ids:return {'items':[],'offset':offset,'limit':limit,'total':total}
    # One round trip; bounded index seeks rather than scanning every retained
    # sample or issuing one database round trip per subscriber.
    lookups=[]
    for cid in ids:
        latest=select(HealthSample.id).where(HealthSample.server_id==server.id,HealthSample.circuit_id==cid).order_by(HealthSample.observed_at.desc()).limit(1).scalar_subquery()
        lookups.append(select(literal(cid).label('cid'),latest.label('sample_id')))
    latest=union_all(*lookups).subquery()
    rows=db.execute(select(HealthSample,HealthBinding.service_id).join(latest,latest.c.sample_id==HealthSample.id).outerjoin(HealthBinding,(HealthBinding.server_id==server.id)&(HealthBinding.circuit_id==HealthSample.circuit_id)).order_by(HealthSample.circuit_id)).all()
    at=now()
    return {'items':[{'circuit_id':sample.circuit_id,'inventory_digest':sample.inventory_digest,'service_id':sid,'at':sample.observed_at,
        'freshness':freshness(server,at) if 0<=(at-utc(sample.observed_at)).total_seconds()<=server.stale_seconds and not sample.metrics.get('availability') else 'stale_or_unavailable',
        'metrics':sample.metrics,'evidence_kind':sample.evidence_kind} for sample,sid in rows],
        'offset':offset,'limit':limit,'total':total}


METRICS={
    'throughput_mbps':('throughput_mbps',),'rtt_p50_ms':('rtt_p50_ms',),
    'tcp_retransmission_percent':('tcp_retransmission_percent',),
    'qoo':('qoo',),'shaped_mbps':('network','traffic','shaped_mbps'),
    'unshaped_mbps':('network','traffic','unshaped_mbps'),
    'total_mbps':('network','traffic','total_mbps'),
    'unshaped_percent':('network','traffic','derived_unshaped_percent'),
    'drops':('drops',),'ecn_marks':('ecn_marks',),
    'unknown_ip_count':('network','device_counts','unknown_ips'),
    'configured_circuits':('network','circuit_counts','configured'),
    'active_circuits':('network','active_rollups')}
SCALAR_METRICS={'unknown_ip_count','configured_circuits','active_circuits'}


def history(db,server,*,circuit_id=None,days=1,resolution='live',metric='throughput_mbps',before=None):
    model=HealthSample if circuit_id is not None else HealthServerSample
    at=now();start=at-timedelta(days=min(days,server.retention_days))
    query=select(model).where(model.server_id==server.id,model.observed_at>=start,model.observed_at<=at)
    if circuit_id is not None:query=query.where(model.circuit_id==circuit_id)
    if before:query=query.where(model.observed_at<before)
    if resolution=='live':
        rows=list(db.scalars(query.order_by(model.observed_at.desc()).limit(100)))
        return {'samples':[{'at':r.observed_at,'metrics':r.metrics if circuit_id is not None else scalar_projection(r.metrics),'evidence_kind':r.evidence_kind} for r in rows],
            'resolution':resolution,'retention_days':server.retention_days,'point_limit':100,'freshness':freshness(server)}
    bucket=func.date_trunc({'day':'day','week':'week','month':'month'}[resolution],model.observed_at,'UTC')
    columns=[bucket.label('at'),func.count().label('observations')]
    for leg in ('down','up'):
        value=model.metrics
        for key in METRICS[metric]+(() if metric in SCALAR_METRICS else (leg,)):value=value[key]
        value=cast(literal(None),Float) if metric in SCALAR_METRICS and leg=='up' else cast(value.as_float(),Float)
        columns.extend([func.avg(value).label(leg+'_mean'),func.min(value).label(leg+'_min'),func.max(value).label(leg+'_max'),func.count(value).label(leg+'_count')])
    aggregated=select(*columns).where(*query.whereclause.clauses).group_by(bucket).order_by(bucket.desc()).limit(400)
    points=[]
    for row in db.execute(aggregated).mappings():
        point=dict(row);point['at']=utc(point['at']).astimezone(timezone.utc);points.append(point)
    return {'samples':points,'resolution':resolution,'metric':metric,'retention_days':server.retention_days,'point_limit':400,
        'semantics':'observations grouped in UTC; nulls excluded, zero preserved; missing buckets not filled; no rate inference from counter averages',
        'qoo_validity':'unverified_not_alert_input' if metric=='qoo' else None,'freshness':freshness(server)}
