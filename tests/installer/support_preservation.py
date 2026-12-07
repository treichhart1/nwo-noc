"""Synthetic support ciphertext and canonical links through existing encrypted recovery."""
SEED = '''
from datetime import timedelta
from uuid import uuid4
import secrets
from sqlalchemy import select
from app.core.database import SessionLocal
from app.signup import crypto
from app.customer_support.models import Conversation,Ticket,Event,now
from app.customers.models import CustomerAccount,CustomerService
with SessionLocal() as db:
 account=CustomerAccount(external_id='SYN-SUPPORT-RECOVERY',name='Synthetic support recovery',phone='+14195550199',source_updated_at=now(),last_synced_at=now());db.add(account);db.flush()
 service=CustomerService(customer_id=account.id,external_id='SYN-SUPPORT-SERVICE-RECOVERY',status='active',service_type='wireless',mapping_state='unknown',source_updated_at=now(),last_synced_at=now());db.add(service);db.flush()
 ticket=Ticket(submission_key=str(uuid4()),digest=crypto.digest('support_recovery','sentinel'),reference='NWO-SUPPORT-RECOVERY',customer_id=account.id,service_id=service.id,status='open',priority='normal');crypto.initialize(ticket,{'notes':'Synthetic support recovery sentinel'});db.add(ticket);db.flush()
 conv=Conversation(id='00000000-0000-4000-a000-000000000040',token_hash=crypto.digest('support_session',secrets.token_urlsafe(32)),customer_id=account.id,service_id=service.id,ticket_reference=ticket.reference,expires_at=now()+timedelta(minutes=30),verified_at=now(),state='ticket_open',public_snapshot={'evidence_status':'unavailable'},pending=False);crypto.initialize(conv,{'history':[{'role':'customer','text':'Synthetic support recovery sentinel'}]});db.add(conv);db.flush()
 event=Event(conversation_id=conv.id,request_key=str(uuid4()),kind='message',ciphertext=crypto.seal(conv,{'text':'Synthetic preserved transcript'}),processed_at=now());db.add(event);db.commit()
'''
PROBE = '''
from sqlalchemy import select
from app.core.database import SessionLocal
from app.signup import crypto
from app.customer_support.models import Conversation,Ticket,Event
from app.customers.models import CustomerService
with SessionLocal() as db:
 conv=db.get(Conversation,'00000000-0000-4000-a000-000000000040');assert conv and conv.verified_at and not conv.pending
 assert crypto.unseal(conv,conv.pii_ciphertext)['history'][0]['text']=='Synthetic support recovery sentinel'
 ticket=db.scalar(select(Ticket).where(Ticket.reference=='NWO-SUPPORT-RECOVERY'));assert ticket and ticket.service_id==conv.service_id and ticket.customer_id==conv.customer_id
 assert db.get(CustomerService,conv.service_id).customer_id==conv.customer_id
 assert crypto.unseal(ticket,ticket.pii_ciphertext)['notes']=='Synthetic support recovery sentinel'
 event=db.scalar(select(Event).where(Event.conversation_id==conv.id));assert event.processed_at and crypto.unseal(conv,event.ciphertext)['text']=='Synthetic preserved transcript'
print('Encrypted support conversation, ticket, verification and canonical links preserved')
'''
