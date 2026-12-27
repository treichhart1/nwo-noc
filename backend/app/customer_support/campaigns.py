"""Reviewed customer SMS on the existing notification plans/recipients/outbox."""
import json
from datetime import datetime,timedelta
from typing import Literal
from uuid import UUID
from pydantic import BaseModel,ConfigDict,Field,model_validator
from sqlalchemy import select,func
from app.core.config import settings
from app.customers.models import CustomerAccount,CustomerService
from app.customers.contracts import e164
from app.models.entities import Device,TelemetrySample,MonitoringAlert,User
from app.notifications import service as ns
from app.notifications.models import NotificationPlan,NotificationRecipient,NotificationDelivery,NotificationAttempt,NotificationSuppression,NotificationContactSuppression
from app.notifications.sms_models import SMSProviderConfig,SMSWebhookEvent
from app.notifications.sms_identity import contact_hash as callback_hash
from app.notifications.sms_transport import segments
from app.services.rf_analytics_queries import utc
from app.signup import crypto
from .channels import protected,unlock

DEGRADATION='Our team is reviewing recorded evidence of a possible service performance issue. Please contact support if you need help. No completion time is promised. Reply STOP to opt out.'

class Campaign(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    request_key:UUID
    provider:Literal['twilio','telnyx']
    number:str
    service_ids:list[int]=Field(min_length=1,max_length=2500)
    purpose:Literal['operational','maintenance','degradation']='operational'
    body:str=Field(min_length=10,max_length=640)
    due_at:datetime
    review_reference:str=Field(min_length=3,max_length=160,pattern=r'^[A-Za-z0-9_.:/ -]+$')

    @model_validator(mode='after')
    def valid(self):
        from .natural import approved_text
        approved_text(self.body)
        if not e164(self.number) or not self.due_at.tzinfo or len(set(self.service_ids))!=len(self.service_ids) or any(type(i) is not int or i<1 for i in self.service_ids):raise ValueError('Unique canonical services, E.164 business sender and aware schedule required')
        if self.purpose=='degradation' and self.body!=DEGRADATION:raise ValueError('Degradation notices use the reviewed evidence-safe template')
        if self.purpose!='degradation' and __import__('re').search(r'\b(outage|restored|restoration)\b',self.body,__import__('re').I):raise ValueError('Use the canonical incident and verified-restoration workflow for outage claims')
        return self


def body(plan):
    marker=plan.snapshot.get('communications')
    if not marker:return plan.message
    if not isinstance(marker,dict) or set(marker)!={'provider','provider_revision','number','purpose','ciphertext','body_hash'}:raise ValueError('Invalid campaign marker')
    data=unlock(marker['ciphertext'])
    if crypto.digest('campaign_body',data['body'])!=marker['body_hash']:raise ValueError('Encrypted campaign content changed')
    return data['body']


def sender_config(plan,config):
    marker=plan.snapshot.get('communications')
    return {**config,'sender':marker['number']} if marker else dict(config)


def snapshot(db,plan,at):
    marker=plan.snapshot['communications']
    body(plan)
    if plan.kind!='customer_broadcast' or plan.incident_id or plan.maintenance_id:raise ValueError('Independent customer-message source required')
    provider=db.get(SMSProviderConfig,marker['provider'])
    if not provider or provider.revision!=marker['provider_revision'] or marker['number'] not in provider.config.get('approved_senders',[]) or marker['number'] not in [provider.config.get('sender'),*provider.config.get('support_senders',[])]:raise ValueError('Approved sender configuration changed')
    from .numbers import registration_status
    from .channels import policy
    if registration_status(policy(db)[1],marker['provider'],marker['number']) in {'rejected','suspended','withdrawn'}:raise ValueError('Sender registration requires review')
    spec=Campaign.model_validate(unlock(marker['ciphertext']))
    if spec.provider!=marker['provider'] or spec.number!=marker['number'] or spec.purpose!=marker['purpose'] or crypto.digest('campaign_body',spec.body)!=marker['body_hash']:raise ValueError('Campaign source changed')
    rows=list(db.scalars(select(CustomerService).where(CustomerService.id.in_(spec.service_ids)).order_by(CustomerService.id)))
    if {s.id for s in rows}!=set(spec.service_ids):raise ValueError('Every selected canonical service must exist')
    accounts={a.id:a for a in db.scalars(select(CustomerAccount).where(CustomerAccount.id.in_({s.customer_id for s in rows})))}
    phone_hashes={ns.contact_hash(e164(a.phone)) for a in accounts.values() if e164(a.phone)}
    native_hashes={callback_hash(e164(a.phone)) for a in accounts.values() if e164(a.phone)}
    held_customers=set(db.scalars(select(NotificationSuppression.customer_id).where(NotificationSuppression.customer_id.in_(accounts))))
    held_contacts=set(db.scalars(select(NotificationContactSuppression.contact_hash).where(NotificationContactSuppression.contact_hash.in_(phone_hashes))))
    stopped=set(db.scalars(select(SMSWebhookEvent.contact_hash).where(SMSWebhookEvent.contact_hash.in_(native_hashes),SMSWebhookEvent.kind=='stop').distinct()))
    recent={};alerts_by_device={};cooldown=set()
    performance={}
    if spec.purpose=='degradation':
        from app.customer_health.service import evidence_batch
        selected_ids=[r.id for r in rows]
        for start in range(0,len(selected_ids),100):performance.update(evidence_batch(db,selected_ids[start:start+100],at=at))
        from sqlalchemy import func
        device_ids={r.device_id for r in rows if r.device_id}
        recent=dict(db.execute(select(TelemetrySample.device_id,func.max(TelemetrySample.sampled_at)).where(TelemetrySample.device_id.in_(device_ids),TelemetrySample.sampled_at>=at-timedelta(seconds=300)).group_by(TelemetrySample.device_id)).all())
        alerts=list(db.execute(select(MonitoringAlert.device_id,MonitoringAlert.id,MonitoringAlert.episode,MonitoringAlert.category,MonitoringAlert.updated_at).where(MonitoringAlert.device_id.in_(device_ids),MonitoringAlert.state=='active').order_by(MonitoringAlert.id).limit(10001)))
        if len(alerts)>10000:raise ValueError('Narrow the audience; active evidence exceeds the bounded review limit')
        for x in alerts:alerts_by_device.setdefault(x.device_id,[]).append(x)
        cooldown=set(db.scalars(select(NotificationDelivery.recipient_key).join(NotificationAttempt,NotificationDelivery.id==NotificationAttempt.delivery_id).join(NotificationPlan,NotificationPlan.id==NotificationDelivery.plan_id).where(NotificationDelivery.recipient_key.in_([str(i) for i in accounts]),NotificationPlan.id!=plan.id,NotificationPlan.kind=='customer_broadcast',NotificationAttempt.acceptance!='not_accepted',NotificationAttempt.created_at>=at-timedelta(days=1)).distinct()))
    duplicates=set(db.scalars(select(NotificationDelivery.recipient_key).join(NotificationAttempt,NotificationDelivery.id==NotificationAttempt.delivery_id).join(NotificationPlan,NotificationPlan.id==NotificationDelivery.plan_id).where(NotificationDelivery.recipient_key.in_([str(i) for i in accounts]),NotificationPlan.id!=plan.id,NotificationPlan.kind=='customer_broadcast',NotificationPlan.snapshot['communications']['body_hash'].as_string()==marker['body_hash'],NotificationAttempt.acceptance!='not_accepted',NotificationAttempt.created_at>=at-timedelta(days=1)).distinct()))
    contacts=set();audience=[]
    for account_id in sorted(accounts):
        a=accounts[account_id];services=[s for s in rows if s.customer_id==a.id];phone=e164(a.phone);h=ns.contact_hash(phone) if phone else None
        reason='eligible'
        if a.source_deleted_at or any(s.source_deleted_at or s.status!='active' for s in services):reason='inactive_source'
        elif any(not 0<=(at-utc(v)).total_seconds()<=settings.customer_support_source_max_age_seconds for v in [a.last_synced_at,*[s.last_synced_at for s in services]]):reason='stale_source'
        elif not phone or a.sms_consent!='granted' or not a.consent_record or a.sms_opt_out or a.communication_preference not in {'sms','both'}:reason='consent_or_contact'
        elif a.id in held_customers or h in held_contacts or callback_hash(phone) in stopped:reason='suppressed'
        elif h in contacts:reason='duplicate_contact'
        elif str(a.id) in duplicates:reason='duplicate_recent'
        evidence=[]
        if spec.purpose=='degradation' and reason=='eligible':
            for service in services:
                observed=recent.get(service.device_id)
                alerts=alerts_by_device.get(service.device_id,[])
                current=[x for x in alerts if 0<=(at-utc(x.updated_at)).total_seconds()<=300]
                if service.mapping_state!='verified':reason='degradation_evidence_unavailable';break
                if observed and 0<=(at-utc(observed)).total_seconds()<=300 and current and len(alerts)<=20:
                    evidence.extend({'id':x.id,'episode':x.episode,'category':x.category,'updated_at':x.updated_at.isoformat()} for x in current)
                else:
                    native=[r for r in performance.get(service.id,[]) if r['freshness']=='current' and r['evidence_kind']=='native_read' and r['findings'] and not r['metrics'].get('availability') and r['observed_at'] and 0<=(at-utc(datetime.fromisoformat(r['observed_at']))).total_seconds()<=300]
                    if not native:reason='degradation_evidence_unavailable';break
                    evidence.extend({'source':'libreqos','server_id':r['server_id'],'circuit_digest':ns.digest(r['circuit_id']),'observed_at':r['observed_at'],'finding_digest':ns.digest({'metrics':r['metrics'],'findings':r['findings']})} for r in native)
            if str(a.id) in cooldown:reason='proactive_cooldown'
        if reason=='eligible':contacts.add(h)
        audience.append({'customer_id':a.id,'service_ids':[s.id for s in services],'contact_hash':h,'state':'eligible' if reason=='eligible' else 'suppressed','reason':reason,'consent_digest':ns.digest(a.consent_record or {}),'evidence':evidence})
    return {'communications':marker,'audience':audience,'request':{'critical_quiet_bypass':False},'policy':ns.policy(db).model_dump(mode='json')}


def create(db,spec,actor,*,at=None):
    at=at or ns.clock();ns.lock(db)
    if not at<=utc(spec.due_at)<=at+timedelta(days=30):raise ValueError('Schedule must be within the next30days')
    key=ns.digest(['customer_broadcast',str(spec.request_key)])
    old=db.scalar(select(NotificationPlan).where(NotificationPlan.dedupe_key==key))
    if old:
        if unlock(old.snapshot['communications']['ciphertext'])!=spec.model_dump(mode='json'):raise ValueError('Request key already used for different content')
        return old
    provider=db.get(SMSProviderConfig,spec.provider)
    if not provider:raise ValueError('Configure the existing SMS provider first')
    marker={'provider':spec.provider,'provider_revision':provider.revision,'number':spec.number,'purpose':spec.purpose,'ciphertext':protected(spec.model_dump(mode='json')),'body_hash':crypto.digest('campaign_body',spec.body)}
    p=NotificationPlan(dedupe_key=key,kind='customer_broadcast',severity='info',confidence='operator_review_required',status='draft',target={'service_ids':spec.service_ids},evidence={'review_reference':spec.review_reference},snapshot={'communications':marker},fingerprint='',created_by=actor,due_at=spec.due_at,message='[Encrypted customer message]',slack_payload={})
    if db.scalar(select(func.count(NotificationPlan.id)).where(NotificationPlan.created_at>=at-timedelta(hours=1)))>=ns.policy(db).max_plans_per_hour:raise ValueError('Existing notification storm limit reached')
    current=snapshot(db,p,at)
    if sum(r['state']=='eligible' for r in current['audience'])>ns.policy(db).max_sms_per_plan:raise ValueError('Audience exceeds existing SMS plan limit')
    p.snapshot=current;p.fingerprint=ns.digest(current);db.add(p);db.flush()
    eligible=0
    for r in current['audience']:
        db.add(NotificationRecipient(plan_id=p.id,customer_id=r['customer_id'],service_ids=r['service_ids'],contact_hash=r['contact_hash'],state=r['state'],reason=r['reason']))
        eligible+=r['state']=='eligible'
    price=provider.config.get('price_per_segment_microunits');p.estimated_cost_microunits=segments(spec.body)*price*eligible if type(price)is int and price>0 else None
    ns.audit(db,actor,'customer_message_drafted',plan_id=p.id,recipient_count=eligible)
    return p
