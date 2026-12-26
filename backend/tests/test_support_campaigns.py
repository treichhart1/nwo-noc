"""Encrypted broadcasts and proactive evidence reuse the canonical notification queue."""
from uuid import uuid4
from datetime import timedelta
from sqlalchemy import select,func
import pytest
from app.customer_support import campaigns
from app.customer_support.models import now
from app.customers.models import CustomerAccount,CustomerService
from app.models.entities import MonitoringAlert
from app.notifications import service as ns
from app.notifications.models import NotificationPlan,NotificationRecipient,NotificationDelivery,NotificationContactSuppression
from test_support_channels import configured,pg_database,context,NUMBER,PEER

@pytest.fixture
def audience(configured):
 f,ids=configured
 with f.begin() as db:
  a=db.get(CustomerAccount,ids['customer']);a.sms_consent='granted';a.consent_record='synthetic written permission';a.communication_preference='sms'
 return f,ids

def spec(ids,at,**kw):
 return campaigns.Campaign(request_key=uuid4(),provider='twilio',number=NUMBER,service_ids=[ids['service']],purpose='operational',body='Please contact the office if you need help with your service. Reply STOP to opt out.',due_at=at+timedelta(minutes=10),review_reference='Synthetic offline operator review',**kw)

def test_encrypted_scheduled_plan_approval_and_idempotency(audience):
 f,ids=audience;at=now();draft=spec(ids,at)
 with f.begin() as db:
  p=campaigns.create(db,draft,ids['user'],at=at)
  assert campaigns.body(p)==draft.body and p.message=='[Encrypted customer message]' and draft.body not in str(p.snapshot)
  assert p.incident_id is None and p.maintenance_id is None
  from app.customer_support.routes import campaign_view
  preview=campaign_view(db,p);assert preview['selected_service_ids']==[ids['service']] and preview['eligible_customer_ids']==[ids['customer']]
  from app.notifications.routes import view
  generic=view(p);assert generic['simulation_only'] is None and generic['body_redacted'] and generic['managed_by']=='sms_communications'
  assert generic['message']=='[Encrypted customer message]'
  assert campaigns.create(db,draft,ids['user'],at=at).id==p.id
  ns.approve(db,p.id,ids['user'],now=at,expected_fingerprint=p.fingerprint);db.flush()
  assert not db.scalar(select(NotificationDelivery.id).where(NotificationDelivery.plan_id==p.id,NotificationDelivery.channel=='slack'))
  queue=list(db.scalars(select(NotificationDelivery).where(NotificationDelivery.plan_id==p.id,NotificationDelivery.channel=='sms')))
  assert len(queue)==1 and queue[0].next_attempt_at==draft.due_at
  assert queue[0].sms_authorization is None # Source approval never authorizes native I/O.
  assert ns.digest(ns.current_snapshot(db,p,at)[0])==p.fingerprint


def test_optout_after_preview_invalidates_approval(audience):
 f,ids=audience;at=now()
 with f.begin() as db:p=campaigns.create(db,spec(ids,at),ids['user'],at=at);pid=p.id;fingerprint=p.fingerprint
 with f.begin() as db:
  db.get(CustomerAccount,ids['customer']).sms_opt_out=True
  with pytest.raises(ValueError):ns.approve(db,pid,ids['user'],now=at,expected_fingerprint=fingerprint)
  assert db.scalar(select(func.count()).select_from(NotificationDelivery).where(NotificationDelivery.plan_id==pid))==0


def test_degradation_requires_fresh_canonical_evidence_and_clearing_invalidates(audience):
 f,ids=audience;at=now();draft=spec(ids,at).model_copy(update={'purpose':'degradation','body':campaigns.DEGRADATION})
 with f.begin() as db:
  p=campaigns.create(db,draft,ids['user'],at=at);assert p.snapshot['audience'][0]['reason']=='degradation_evidence_unavailable'
  alert=MonitoringAlert(device_id=ids['device'],series='synthetic',rule='weak_signal',category='rf',severity='warning',state='active',first_seen_at=at,updated_at=at,evidence={})
  db.add(alert);db.flush()
  second=draft.model_copy(update={'request_key':uuid4()});p2=campaigns.create(db,second,ids['user'],at=at)
  assert p2.snapshot['audience'][0]['state']=='eligible'
  alert.state='cleared';db.flush()
  assert ns.digest(ns.current_snapshot(db,p2,at)[0])!=p2.fingerprint


def test_bad_source_unsafe_body_and_past_schedule_rejected(audience):
 f,ids=audience;at=now()
 with pytest.raises(ValueError):spec(ids,at).model_validate({**spec(ids,at).model_dump(),'body':'Service restored now. Reply STOP to opt out.'})
 with f.begin() as db:
  with pytest.raises(ValueError):campaigns.create(db,spec(ids,at).model_copy(update={'due_at':at-timedelta(minutes=1)}),ids['user'],at=at)
  with pytest.raises(ValueError):campaigns.create(db,spec(ids,at).model_copy(update={'service_ids':[9999999]}),ids['user'],at=at)
  assert db.scalar(select(func.count()).select_from(NotificationPlan))==0
