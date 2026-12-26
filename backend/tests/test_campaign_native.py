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
