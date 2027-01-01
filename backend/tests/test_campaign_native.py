"""Actual canonical native worker with isolated mocked HTTP, never live messages."""
from datetime import timedelta
from uuid import uuid4
import pytest,httpx
from sqlalchemy import select
from cryptography.fernet import Fernet
from app.core.config import settings
from app.customer_support import campaigns
from app.notifications import sms_service as service
from app.notifications import service as ns
from app.notifications.models import NotificationDelivery as Delivery,NotificationAttempt as Attempt
from app.notifications.sms_models import SMSRouting as Routing,SMSProviderConfig as Provider
from test_sms_postgres import native,network,imported,inventory,postgres_db,receipt,NOW
from test_sms_providers import SENDER

@pytest.mark.parametrize('name',['twilio','telnyx'])
def test_encrypted_campaign_uses_native_queue_and_current_approval(native,tmp_path,monkeypatch,name):
 x=native
 key=tmp_path/'campaign.key';key.write_bytes(Fernet.generate_key());key.chmod(0o600);monkeypatch.setattr(settings,'signup_pii_key_file',str(key))
 x.delivery.state='cancelled'
 routing=x.db.get(Routing,1);routing.config={'primary':name,'secondary':None,'failover':False};routing.revision+=1
 row=x.db.get(Provider,name);row.config={**row.config,'categories':row.config['categories']+['customer_broadcast']};row.revision+=1
 x.account.last_synced_at=NOW;x.service.last_synced_at=NOW;x.db.flush()
 spec=campaigns.Campaign(request_key=uuid4(),provider=name,number=SENDER,service_ids=[x.service.id],purpose='operational',body='Please contact the office if you need help with your service. Reply STOP to opt out.',due_at=NOW,review_reference='Synthetic exact native fixture review')
 p=campaigns.create(x.db,spec,x.admin.id,at=NOW);ns.approve(x.db,p.id,x.admin.id,now=NOW,expected_fingerprint=p.fingerprint);x.db.flush()
 d=x.db.scalar(select(Delivery).where(Delivery.plan_id==p.id,Delivery.channel=='sms'))
 assert d and d.sms_authorization is None
 service.authorize_delivery(x.db,d.id,x.admin.id,'Synthetic native release',p.fingerprint);x.db.flush()
 result=service.run_native_batch(x.factory,transports={name:receipt(name,spec.body)},now=NOW+timedelta(seconds=1),limit=1)
 x.db.expire_all();d=x.db.get(Delivery,d.id)
 assert result['processed']==1 and d.state=='accepted'
 attempt=x.db.scalar(select(Attempt).where(Attempt.delivery_id==d.id))
 assert attempt.content_hash==ns.digest(spec.body) and attempt.acceptance=='accepted'
 assert spec.body not in str(p.snapshot)


@pytest.mark.parametrize('name',['twilio','telnyx'])
def test_campaign_business_sender_and_signed_delivery_receipt(native,tmp_path,monkeypatch,name):
 import test_sms_providers
 from app.notifications.sms_callbacks import apply_callback
 from urllib.parse import parse_qs
 x=native;alt='+14195550999'
 key=tmp_path/'campaign-alt.key';key.write_bytes(Fernet.generate_key());key.chmod(0o600);monkeypatch.setattr(settings,'signup_pii_key_file',str(key))
 x.delivery.state='cancelled';routing=x.db.get(Routing,1);routing.config={'primary':name,'secondary':None,'failover':False};routing.revision+=1
 row=x.db.get(Provider,name);row.config={**row.config,'categories':row.config['categories']+['customer_broadcast'],'approved_senders':[SENDER,alt],'support_senders':[alt]};row.revision+=1
 x.account.last_synced_at=NOW;x.service.last_synced_at=NOW;x.db.flush()
 spec=campaigns.Campaign(request_key=uuid4(),provider=name,number=alt,service_ids=[x.service.id],purpose='operational',body='Please contact our team if you need help. Reply STOP to opt out.',due_at=NOW,review_reference='Synthetic separate sender review')
 p=campaigns.create(x.db,spec,x.admin.id,at=NOW);ns.approve(x.db,p.id,x.admin.id,now=NOW,expected_fingerprint=p.fingerprint);x.db.flush();d=x.db.scalar(select(Delivery).where(Delivery.plan_id==p.id,Delivery.channel=='sms'))
 service.authorize_delivery(x.db,d.id,x.admin.id,'Synthetic native release',p.fingerprint);x.db.flush();monkeypatch.setattr(test_sms_providers,'SENDER',alt)
 def transport(request):
  data=parse_qs(request.content.decode()) if name=='twilio' else __import__('json').loads(request.content)
  assert data['From' if name=='twilio' else 'from']==([alt] if name=='twilio' else alt)
  return httpx.Response(201 if name=='twilio' else 200,json=test_sms_providers.response(name,body=spec.body))
 service.run_native_batch(x.factory,transports={name:httpx.MockTransport(transport)},now=NOW+timedelta(seconds=1),limit=1);x.db.expire_all();assert x.db.get(Delivery,d.id).state=='accepted'
 payload,headers=test_sms_providers.twilio_event(text=spec.body,status='delivered') if name=='twilio' else test_sms_providers.telnyx_event(x.signing,text=spec.body,raw='delivered',now=NOW)
 apply_callback(x.db,name,payload,headers,now=NOW);x.db.flush();assert x.db.get(Delivery,d.id).state=='delivered'


@pytest.mark.parametrize('outcome',['consent_withdrawal','ambiguous_acceptance'])
def test_campaign_rechecks_consent_and_quarantines_uncertain_submission(native,tmp_path,monkeypatch,outcome):
 from app.notifications.sms_transport import SMSFailure
 x=native;name='twilio'
 key=tmp_path/'campaign-negative.key';key.write_bytes(Fernet.generate_key());key.chmod(0o600);monkeypatch.setattr(settings,'signup_pii_key_file',str(key))
 x.delivery.state='cancelled';row=x.db.get(Provider,name);row.config={**row.config,'categories':row.config['categories']+['customer_broadcast']};row.revision+=1
 x.account.last_synced_at=NOW;x.service.last_synced_at=NOW;x.db.flush()
 spec=campaigns.Campaign(request_key=uuid4(),provider=name,number=SENDER,service_ids=[x.service.id],purpose='operational',body='Please contact the office if you need help. Reply STOP to opt out.',due_at=NOW,review_reference='Synthetic failure contract review')
 p=campaigns.create(x.db,spec,x.admin.id,at=NOW);ns.approve(x.db,p.id,x.admin.id,now=NOW,expected_fingerprint=p.fingerprint);x.db.flush()
 d=x.db.scalar(select(Delivery).where(Delivery.plan_id==p.id,Delivery.channel=='sms'));service.authorize_delivery(x.db,d.id,x.admin.id,'Synthetic native release',p.fingerprint);x.db.flush()
 if outcome=='consent_withdrawal':
  x.account.sms_opt_out=True;x.db.flush()
  assert service.reserve(x.db,NOW) is None
  assert d.state=='suppressed'
  assert not x.db.scalar(select(Attempt.id).where(Attempt.delivery_id==d.id))
 else:
  ident=service.reserve(x.db,NOW);assert ident
  service.finish(x.db,ident,failure=SMSFailure('timeout'),now=NOW)
  assert x.db.get(Attempt,ident).acceptance=='unknown' and d.state=='reconciliation_required'
  assert service.reserve(x.db,NOW+timedelta(minutes=5)) is None
  with pytest.raises(ValueError):service.manual_failover(x.db,d.id,x.admin.id,'No proof of rejection')


@pytest.mark.parametrize('selected,primary',[('twilio','telnyx'),('telnyx','twilio')])
def test_reviewed_campaign_uses_selected_authorized_provider_without_changing_primary(native,tmp_path,monkeypatch,selected,primary):
 x=native
 key=tmp_path/'campaign-routing.key';key.write_bytes(Fernet.generate_key());key.chmod(0o600);monkeypatch.setattr(settings,'signup_pii_key_file',str(key))
 x.delivery.state='cancelled';routing=x.db.get(Routing,1);routing.config={'primary':primary,'secondary':selected,'failover':False};routing.revision+=1
 provider=x.db.get(Provider,selected);provider.config={**provider.config,'categories':provider.config['categories']+['customer_broadcast']};provider.revision+=1
 x.account.last_synced_at=NOW;x.service.last_synced_at=NOW;x.db.flush()
 spec=campaigns.Campaign(request_key=uuid4(),provider=selected,number=SENDER,service_ids=[x.service.id],purpose='operational',body='Please contact the office if you need help. Reply STOP to opt out.',due_at=NOW,review_reference='Synthetic explicit provider review')
 p=campaigns.create(x.db,spec,x.admin.id,at=NOW);ns.approve(x.db,p.id,x.admin.id,now=NOW,expected_fingerprint=p.fingerprint);x.db.flush()
 d=x.db.scalar(select(Delivery).where(Delivery.plan_id==p.id,Delivery.channel=='sms'));service.authorize_delivery(x.db,d.id,x.admin.id,'Synthetic explicit provider release',p.fingerprint);x.db.flush()
 service.run_native_batch(x.factory,transports={selected:receipt(selected,spec.body)},now=NOW+timedelta(seconds=1),limit=1);x.db.expire_all()
 d=x.db.get(Delivery,d.id);assert d.state=='accepted' and d.sms_provider==selected
 assert x.db.get(Routing,1).config=={'primary':primary,'secondary':selected,'failover':False}
 assert not x.db.scalar(select(Attempt.id).where(Attempt.delivery_id==d.id,Attempt.provider_name!=selected))


def test_campaign_cannot_select_provider_outside_reviewed_routing(native,tmp_path,monkeypatch):
 x=native;key=tmp_path/'campaign-unrouted.key';key.write_bytes(Fernet.generate_key());key.chmod(0o600);monkeypatch.setattr(settings,'signup_pii_key_file',str(key))
 x.delivery.state='cancelled';routing=x.db.get(Routing,1);routing.config={'primary':'twilio','secondary':None,'failover':False};routing.revision+=1
 provider=x.db.get(Provider,'telnyx');provider.config={**provider.config,'categories':provider.config['categories']+['customer_broadcast']};provider.revision+=1
 x.account.last_synced_at=NOW;x.service.last_synced_at=NOW;x.db.flush()
 spec=campaigns.Campaign(request_key=uuid4(),provider='telnyx',number=SENDER,service_ids=[x.service.id],purpose='operational',body='Please contact the office if you need help. Reply STOP to opt out.',due_at=NOW,review_reference='Synthetic unrouted provider review')
 p=campaigns.create(x.db,spec,x.admin.id,at=NOW);ns.approve(x.db,p.id,x.admin.id,now=NOW,expected_fingerprint=p.fingerprint);x.db.flush();d=x.db.scalar(select(Delivery).where(Delivery.plan_id==p.id,Delivery.channel=='sms'))
 with pytest.raises(ValueError,match='approved routing'):service.authorize_delivery(x.db,d.id,x.admin.id,'Synthetic unauthorized provider release',p.fingerprint)
 assert d.sms_authorization is None and d.sms_provider is None
 assert not x.db.scalar(select(Attempt.id).where(Attempt.delivery_id==d.id))
