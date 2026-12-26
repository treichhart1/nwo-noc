"""Bounded, private descriptive correlation; never a causal or churn prediction claim."""
from datetime import timedelta
from sqlalchemy import select,func,case
from app.customer_health.service import fleet
from app.customers.models import CustomerService,CustomerAccount
from app.customers.powercode_models import PowercodeServiceHistory
from app.retention.models import Case
from app.customers.models import IncidentCustomer
from .models import Ticket,now
from app.core.config import settings
from app.customers.evidence import source_times_current


def report(db,*,offset=0,days=90,site_id=None):
    at=now();lo=at-timedelta(days=days)
    query=select(CustomerService,CustomerAccount).join(CustomerAccount,CustomerAccount.id==CustomerService.customer_id)
    if site_id:query=query.where(CustomerService.site_id==site_id)
    page=db.execute(query.order_by(CustomerService.id).offset(offset).limit(51)).all()
    selected=page[:50]
    from app.customer_health.projection import statement
    health_query,_=statement(at)
    observations={r[0].id:r for r in db.execute(health_query.where(CustomerService.id.in_([s.id for s,a in selected])))}
    visible=[]
    for service,account in selected:
        r=observations.get(service.id)
        fresh=not service.source_deleted_at and not account.source_deleted_at and source_times_current(account.last_synced_at,service.last_synced_at,at,settings.customer_support_source_max_age_seconds)
        visible.append({'service_id':service.id,'customer_id':service.customer_id,'health':{'state':r[7] if r else 'inactive_or_retired_source','observed_at':r[9].isoformat() if r and r[9] else None},'source_freshness':'current' if fresh else 'stale_or_retired'})
    ids={r['customer_id'] for r in visible};service_ids={r['service_id'] for r in visible}
    tickets={r.customer_id:r for r in db.execute(select(Ticket.customer_id,func.count(Ticket.reference).label('tickets'),func.sum(case((Ticket.status.notin_(['resolved','closed']),1),else_=0)).label('unresolved')).where(Ticket.customer_id.in_(ids),Ticket.created_at>=lo,Ticket.created_at<=at).group_by(Ticket.customer_id))}
    cancellations=dict(db.execute(select(Case.customer_id,func.count(Case.id)).where(Case.customer_id.in_(ids),Case.created_at>=lo,Case.created_at<=at).group_by(Case.customer_id)).all())
    disconnects=set(db.scalars(select(PowercodeServiceHistory.service_id).where(PowercodeServiceHistory.service_id.in_(service_ids),PowercodeServiceHistory.status=='disconnected',PowercodeServiceHistory.previous_status.is_not(None),PowercodeServiceHistory.previous_status!='disconnected',PowercodeServiceHistory.source_updated_at>=lo,PowercodeServiceHistory.source_updated_at<=at).distinct()))
    impacts=dict(db.execute(select(IncidentCustomer.service_id,func.count(func.distinct(IncidentCustomer.incident_id))).where(IncidentCustomer.service_id.in_(service_ids),IncidentCustomer.classification=='confirmed',IncidentCustomer.evaluated_at>=lo,IncidentCustomer.evaluated_at<=at).group_by(IncidentCustomer.service_id)).all())
    contracts={s.id:s for s,a in selected}
    rows=[]
    for r in visible:
        t=tickets.get(r['customer_id']);s=contracts[r['service_id']]
        rows.append({'customer_id':r['customer_id'],'service_id':r['service_id'],'health':r['health']['state'],'source_freshness':r['source_freshness'],'observed_at':r['health']['observed_at'],'ticket_count_for_account':int(t.tickets) if t else 0,'unresolved_tickets_for_account':int(t.unresolved) if t else 0,'cancellation_requests_for_account':cancellations.get(r['customer_id'],0),'observed_service_disconnect':r['service_id'] in disconnects,'recorded_confirmed_incidents':impacts.get(r['service_id'],0),'current_recurring_charge':str(s.monthly_recurring) if s.monthly_recurring is not None else None,'currency':s.currency,'revenue_basis':s.revenue_basis})
    return {'at':at.isoformat(),'lookback_days':days,'items':rows,'next_offset':offset+50 if len(page)>50 else None,'visible_unique_accounts':len(ids),'visible_services':len(rows),'churn_rate':None,'scope':'Descriptive coexistence, not causation or validated prediction. Account ticket/request counts repeat on service rows: do not sum them. Cancellation requests are not disconnections. Current recurring charges are not lost or billed revenue; use existing retention analytics for historical revenue and validated denominators. Confirmed incident counts reflect retained mappings, not guaranteed exhaustive historical coverage.','source':'Canonical imported/synchronized records; native Powercode compatibility and live monitoring acceptance remain separate'}
