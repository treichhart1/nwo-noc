"""Bounded on-call dispatch through canonical tickets, audit history and Slack outbox."""
from datetime import datetime,timedelta
from uuid import uuid5,NAMESPACE_URL
from sqlalchemy import select,func,text
from fastapi import HTTPException
from app.models.entities import User
from app.customers.models import CustomerAccount
from app.signup import crypto
from app.services.rf_analytics_queries import utc
from .models import Ticket,TicketActivity,Conversation,OnCallState,now
from . import workspace
from .channels import policy


def cycle(db,row):
    state=db.get(OnCallState,row.reference)
    return (state.cycle,utc(state.cycle_at)) if state else (0,utc(row.created_at))


def reset(db,row):
    state=db.get(OnCallState,row.reference)
    if state:
        state.cycle+=1;state.cycle_at=now();state.acknowledged_at=None;state.acknowledged_by=None


def priority(db,row,cfg,at):
    account=db.get(CustomerAccount,row.customer_id) if row.customer_id else None
    for rule in cfg.priority_rules:
        if rule.customer_id==row.customer_id and account and not account.source_deleted_at and utc(rule.expires_at)>at:
            return {'category':rule.category,'reference':rule.reference,'ack_minutes':cfg.priority_ack_minutes,'source':'administrator_reviewed_policy_not_inferred'}
    return {'category':'standard','ack_minutes':cfg.on_call_ack_minutes,'source':'default_policy'}


def status(db,row,cfg,at):
    cycle_id,since=cycle(db,row)
    state=db.get(OnCallState,row.reference)
    ack=state if state and state.acknowledged_at else None
    if ack:
        member=db.get(User,ack.acknowledged_by)
        from .numbers import ticket_scope as number_ticket_scope
        if not member or not member.is_active or member.role not in {'admin','operator','technician'} or (member.role=='technician' and row.assigned_to!=member.id) or not db.scalar(select(Ticket.reference).where(Ticket.reference==row.reference,*number_ticket_scope(db,member,Ticket))):ack=None
    rule=priority(db,row,cfg,at)
    return {'cycle':cycle_id,'since':since.isoformat(),'acknowledged':bool(ack),'acknowledged_by':ack.acknowledged_by if ack else None,'deadline':(since+timedelta(minutes=rule['ack_minutes'])).isoformat(),'priority_policy':rule,'scope':'Internal acknowledgement target; no customer response-time or restoration promise'}


def acknowledge(db,reference,user,key):
    row=workspace.scope(db,reference,user,lock=True)
    if row.status in {'resolved','closed'}:raise HTTPException(409,'Ticket is not awaiting on-call response')
    if user.role!='admin' and row.assigned_to!=user.id:raise HTTPException(403,'Only assigned staff or an administrator can acknowledge')
    ident,_=cycle(db,row);request='oncall-ack:'+str(key)
    previous=db.scalar(select(TicketActivity).where(TicketActivity.reference==reference,TicketActivity.request_key==request))
    if previous:
        data=crypto.unseal(row,previous.ciphertext)
        if previous.actor_id!=user.id or data.get('cycle')!=ident:raise HTTPException(409,'Acknowledgement key has already been used')
        return
    state=db.get(OnCallState,row.reference)
    if not state:
        state=OnCallState(reference=row.reference,cycle=0,cycle_at=row.created_at);db.add(state)
    state.acknowledged_at=now();state.acknowledged_by=user.id
    workspace.activity(db,row,'oncall_ack',{'cycle':ident,'note':'Staff acknowledged responsibility for internal follow-up'},actor=user.id,request_key=request)


def dispatch(db,*,at=None):
    at=at or now();row,cfg=policy(db)
    if not row or not cfg.on_call_enabled:return {'reviewed':0,'dispatched':0,'enabled':False}
    row,cfg=policy(db,authorized=True)
    actor=db.get(User,row.authorized_by)
    from app.signup.models import PublicBudget
    from sqlalchemy.dialects.postgresql import insert
    tick=at.replace(second=0,microsecond=0)
    claimed=db.scalar(insert(PublicBudget).values(key=crypto.digest('oncall_tick',str(row.revision)),window=tick,count=1).on_conflict_do_nothing().returning(PublicBudget.count))
    if claimed is None:return {'reviewed':0,'dispatched':0,'enabled':True}
    tickets=list(db.scalars(select(Ticket).outerjoin(OnCallState,OnCallState.reference==Ticket.reference).where(Ticket.closed_at.is_(None),Ticket.status.notin_(['closed','resolved']),Ticket.wrapped_key!='').order_by(func.coalesce(OnCallState.reviewed_at,Ticket.created_at),Ticket.reference).limit(50).with_for_update(of=Ticket,skip_locked=True)))
    dispatched=0
    for ticket in tickets:
        state=db.get(OnCallState,ticket.reference)
        if state is None:
            state=OnCallState(reference=ticket.reference,cycle=0,cycle_at=ticket.created_at);db.add(state)
        state.reviewed_at=at
        current=status(db,ticket,cfg,at)
        if current['acknowledged']:continue
        since=utc(datetime.fromisoformat(current['since']))
        age=(at-since).total_seconds()/60
        if age<current['priority_policy']['ack_minutes']:continue
        level=min(3,1+int(age//cfg.on_call_escalation_minutes))
        bindings=list(db.scalars(select(Conversation.id).where(Conversation.ticket_reference==ticket.reference,Conversation.state!='closed',Conversation.expires_at>at).order_by(Conversation.id).limit(101)))
        if len(bindings)>100:continue
        from .channel_models import SupportBinding
        numbers=set(db.scalars(select(SupportBinding.number).where(SupportBinding.conversation_id.in_(bindings)))) if bindings else set()
        shifts=[s for s in cfg.on_call_shifts if s.level<=level and utc(s.starts_at)<=at<utc(s.ends_at) and (s.number is None or numbers=={s.number})]
        if shifts:
            level=max(s.level for s in shifts);shifts=[s for s in shifts if s.level==level]
        if len(shifts)!=1:continue # Missing/ambiguous coverage never guesses an assignee.
        shift=shifts[0];staff=db.get(User,shift.staff_id)
        if not staff or not staff.is_active or staff.role not in {'admin','operator','technician'}:continue
        from .numbers import scope as number_scope
        if any(not db.scalar(select(Conversation.id).where(Conversation.id==c,*number_scope(db,staff,Conversation))) for c in bindings):continue
        key='oncall:'+str(uuid5(NAMESPACE_URL,':'.join(map(str,[ticket.reference,current['cycle'],row.revision,shift.id,level]))))
        if db.scalar(select(TicketActivity.id).where(TicketActivity.reference==ticket.reference,TicketActivity.request_key==key)):continue
        # Never race an in-flight conversation delivery or silently revoke another worker's claim.
        import hashlib
        if any(not db.scalar(text('SELECT pg_try_advisory_xact_lock(74004,:key)'),{'key':int.from_bytes(hashlib.sha256(c.encode()).digest()[:4],'big',signed=True)}) for c in bindings):continue
        ticket.assigned_to=staff.id;ticket.revision+=1
        if ticket.status in {'open','reopened'}:ticket.status='assigned'
        for c in bindings:
            conv=db.scalar(select(Conversation).where(Conversation.id==c).with_for_update());conv.assigned_to=staff.id;conv.takeover=True;conv.control_revision+=1
        db.flush()
        notice={'status':'not_requested'}
        if cfg.on_call_auto_slack:
            from app.notifications import slack_service
            try:
                with db.begin_nested():
                    plan=slack_service.prepare(db,'support_ticket',ticket.reference,actor.id)
                    slack_service.approve(db,plan.id,actor.id,row.authorization_reference,plan.fingerprint)
                    notice={'status':'approved_outbox_not_delivery','plan_id':plan.id}
            except (ValueError,LookupError,OSError):notice={'status':'unavailable_requires_configuration_review'}
        push={'status':'not_requested'}
        from app.notifications import pushover_service
        if pushover_service.on_call_enabled(db):
            try:
                with db.begin_nested():
                    plan=pushover_service.prepare(db,'support_ticket',ticket.reference,actor.id)
                    pushover_service.approve(db,plan.id,actor.id,row.authorization_reference,plan.fingerprint,staff_id=staff.id)
                    push={'status':'approved_outbox_not_delivery','plan_id':plan.id}
            except (ValueError,LookupError,OSError):push={'status':'unavailable_requires_configuration_review'}
        workspace.activity(db,ticket,'oncall_dispatch',{'cycle':current['cycle'],'level':level,'shift_id':str(shift.id),'assigned_to':staff.id,'policy_revision':row.revision,'notice':notice,'push':push,'note':'Reviewed on-call policy dispatched internal follow-up; no billing, customer message or device change'},actor=actor.id,request_key=key)
        dispatched+=1
    return {'reviewed':len(tickets),'dispatched':dispatched,'enabled':True,'scope':'Bounded50 canonical tickets; existing outbox only'}


def outage_announcement(db,service_id,at):
    row,cfg=policy(db)
    if not row or not cfg.outage_modes:return None
    try:policy(db,authorized=True)
    except ValueError:return None
    from app.notifications.models import NotificationPlan,NotificationRecipient
    from app.notifications.service import current_snapshot,digest
    notices=[]
    for mode in cfg.outage_modes:
        if not mode.enabled or utc(mode.expires_at)<=at or (mode.service_ids and service_id not in mode.service_ids):continue
        plan=db.get(NotificationPlan,mode.plan_id)
        if not plan or plan.status not in {'approved','complete'} or plan.kind not in {'outage','update','extended','maintenance','rescheduled'}:continue
        try:current,_=current_snapshot(db,plan,at)
        except (ValueError,LookupError,OSError):continue
        if digest(current)!=plan.fingerprint:continue
        # JSON containment differs across dialects; verify bounded canonical service lists explicitly.
        from sqlalchemy import cast
        from sqlalchemy.dialects.postgresql import JSONB
        if not db.scalar(select(NotificationRecipient.id).where(NotificationRecipient.plan_id==plan.id,cast(NotificationRecipient.service_ids,JSONB).contains([service_id])).limit(1)):continue
        text='A reviewed service incident affects your selected service. No completion time is promised. You may request human assistance.' if plan.incident_id else 'Our team has approved maintenance information for your selected service. Please contact support for the reviewed schedule. No completion time is promised.'
        notices.append({'text':text,'source':'operator_approved_current_source','expires_at':mode.expires_at.isoformat(),'maintenance':bool(plan.maintenance_id)})
    return notices[0] if len(notices)==1 else None # Conflicting manual announcements require review.
