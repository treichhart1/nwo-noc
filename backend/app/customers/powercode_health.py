"""Existing Customer Health enrichment; never a separate scoring engine."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal,InvalidOperation
from sqlalchemy import select, func, or_
from sqlalchemy.orm import aliased
from app.customers.models import CustomerService
from app.customers.powercode_models import PowercodeConnection, PowercodeObservation
from app.customers.powercode_evidence import read as read_observation


def association_current(service, account, at):
    """Transaction-local proof shared by the existing health projections."""
    assignment,customer=aliased(PowercodeObservation),aliased(PowercodeObservation)
    source=service.source_refs['powercode']['source'].as_string()
    assignment_id=service.source_refs['powercode']['assignment_id'].as_string()
    customer_id=service.source_refs['powercode']['customer_id'].as_string()
    verified=select(assignment.external_id).join(customer,
        (customer.source_key==assignment.source_key)&(customer.observed_at==assignment.observed_at)).where(
        assignment.source_key==source,assignment.kind=='assignment',assignment.service_id==service.id,
        assignment.external_id==assignment_id,assignment.customer_id==service.customer_id,
        assignment.review_state.in_(['source_identity','administrator_reviewed']),
        customer.kind=='customer',customer.customer_id==account.id,
        customer.external_id==customer_id,
        customer.review_state.in_(['source_identity','administrator_reviewed']),
        assignment.observed_at>=at-timedelta(seconds=3600),assignment.observed_at<=at).correlate(service,account).exists()
    return or_(source.is_(None),verified)


def finite_limit(value):
    if value is None or isinstance(value,bool):return None
    try:
        number=Decimal(str(value))
        return number if number.is_finite() and 0<=number<=1000000 else None
    except (ValueError,TypeError,InvalidOperation):
        return None


def reviewed_complaints(db, connection, customer_id, at):
    from zoneinfo import ZoneInfo
    from app.customers.powercode_snapshot import local_watermark
    from app.integrations.read_only import IntegrationFailure
    rows=db.scalars(select(PowercodeObservation).where(PowercodeObservation.source_key==connection.source_key,
        PowercodeObservation.kind=='ticket',PowercodeObservation.customer_id==customer_id,
        PowercodeObservation.classification.in_(['performance_complaint','reliability'])).order_by(PowercodeObservation.external_id).limit(1001))
    recent,native,unknown=0,True,0
    for index,row in enumerate(rows):
        if index>=1000:
            return {'count':None,'native_only':False,'unknown_dates':None,'bounded':True}
        data=read_observation(row)
        zone=(connection.native_options or {}).get('server_timezone')
        try:
            raw=local_watermark(data.get('Created'),zone)
            created=datetime.strptime(raw,'%Y-%m-%d %H:%M:%S').replace(tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
        except (IntegrationFailure,ValueError,TypeError,KeyError):
            unknown+=1
            continue
        observed=row.observed_at if row.observed_at.tzinfo else row.observed_at.replace(tzinfo=timezone.utc)
        if at-timedelta(days=30)<=created<=at and 0<=(at-observed).total_seconds()<=3600:
            recent+=1
            native=native and row.evidence_kind=='native_read'
    return {'count':recent,'native_only':native,'unknown_dates':unknown,'bounded':False}


def profile(db, service_id, libreqos, *, at=None):
    try:
        return _profile(db,service_id,libreqos,at=at)
    except (ValueError,OSError):
        return {'status':'unavailable','reason':'private_evidence_verification_required',
            'findings':[],'support_ticket_count':None,'automatic_changes_allowed':False}


def _profile(db, service_id, libreqos, *, at=None):
    at = at or datetime.now(timezone.utc)
    service = db.get(CustomerService, service_id)
    refs = (service.source_refs or {}).get('powercode') if service else None
    unavailable = {'status': 'unavailable', 'findings': [], 'support_ticket_count': None}
    if not isinstance(refs,dict):
        return unavailable
    connection = db.get(PowercodeConnection, 1)
    if not connection or connection.source_key != refs.get('source'):
        return unavailable
    assignment = db.get(PowercodeObservation, (connection.source_key, 'assignment', refs.get('assignment_id')))
    if not assignment or assignment.service_id != service_id or assignment.customer_id!=service.customer_id:
        return unavailable
    if assignment.review_state not in {'source_identity','administrator_reviewed'}:
        return {'status':'stale_or_conflicting','findings':[],'support_ticket_count':None}
    account=db.get(PowercodeObservation,(connection.source_key,'customer',refs.get('customer_id')))
    if not account or account.customer_id!=service.customer_id or account.observed_at!=assignment.observed_at or account.review_state not in {'source_identity','administrator_reviewed'}:
        return {'status':'stale_or_conflicting','findings':[],'support_ticket_count':None}
    observed = assignment.observed_at
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    fresh = 0 <= (at-observed).total_seconds() <= 3600
    findings = []
    configured = {'down': service.download_mbps, 'up': service.upload_mbps}
    if fresh:
        for evidence in libreqos:
            if evidence.get('freshness') != 'current':
                continue
            metrics=evidence.get('metrics')
            limits = metrics.get('configured_mbps') if isinstance(metrics,dict) else None
            limits = limits if isinstance(limits,dict) else {}
            for direction in ('down', 'up'):
                powercode, shaping = configured.get(direction), limits.get(direction)
                compared_powercode,compared_shaping=finite_limit(powercode),finite_limit(shaping)
                if compared_powercode is not None and compared_shaping is not None and compared_powercode!=compared_shaping:
                    findings.append({'pattern': 'configured_shaping_difference', 'classification': 'observed_configuration_difference',
                        'effective_policy_verified':False,'equipment_override_status':'unverified',
                        'evidence_kind': 'native_read' if assignment.evidence_kind=='native_read' and evidence.get('evidence_kind')=='native_read' else 'fixture_or_unverified',
                        'direction': direction, 'powercode_configured_mbps': powercode,
                        'libreqos_configured_mbps': shaping, 'automatic_changes_allowed': False})
    ticket_count = db.scalar(select(func.count()).select_from(PowercodeObservation).where(
        PowercodeObservation.source_key==connection.source_key, PowercodeObservation.kind=='ticket',
        PowercodeObservation.customer_id==service.customer_id))
    data = read_observation(assignment)
    account_data=read_observation(account)
    account_rows=account_data.get('variants') or []
    rows = data.get('variants') or []
    complaints=reviewed_complaints(db,connection,service.customer_id,at)
    current_network=[e for e in libreqos if e.get('freshness')=='current' and e.get('findings')]
    if fresh and complaints['count'] is not None and complaints['count']>=2 and (findings or current_network):
        findings.append({'pattern':'reviewed_support_history_correlated_with_degradation','classification':'correlated_not_causal',
            'recent_reviewed_complaints':complaints['count'],'automatic_changes_allowed':False,
            'evidence_kind':'native_read' if complaints['native_only'] and assignment.evidence_kind=='native_read'
                and all(e.get('evidence_kind')=='native_read' for e in current_network)
                and all(f.get('evidence_kind')=='native_read' for f in findings) else 'fixture_or_unverified'})
    return {'status': 'current' if fresh else 'stale', 'source': 'powercode_installed_v26_12_18',
        'observed_at': observed.isoformat(), 'service_status': service.status, 'plan': service.plan,
        'account_status_raw':account_rows[0].get('Status') if len(account_rows)==1 else None,
        'account_reference':account_rows[0].get('CustomerNum') if len(account_rows)==1 else None,
        'configured_mbps': configured, 'speed_basis': 'configured_sustained_not_advertised_or_speed_test',
        'raw_package': (rows[0].get('service') or {}).get('internetInfo') if len(rows)==1 else None,
        'support_ticket_count': ticket_count, 'ticket_scope': 'external_all_statuses_not_local_open_queue',
        'reviewed_complaints_30_days':complaints,
        'evidence_kind': assignment.evidence_kind,
        'findings': findings, 'automatic_changes_allowed': False}
