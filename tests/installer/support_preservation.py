"""Synthetic support ciphertext and canonical links through existing encrypted recovery."""
SEED = '''
from datetime import timedelta
from uuid import uuid4
import secrets
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import entities  # register every canonical foreign-key target before flush
from app.signup import crypto
from app.customer_support.models import Conversation,Ticket,Event,TicketActivity,now
from app.customers.models import CustomerAccount,CustomerService
with SessionLocal() as db:
 account=CustomerAccount(external_id='SYN-SUPPORT-RECOVERY',name='Synthetic support recovery',phone='+14195550199',source_updated_at=now(),last_synced_at=now());db.add(account);db.flush()
 service=CustomerService(customer_id=account.id,external_id='SYN-SUPPORT-SERVICE-RECOVERY',status='active',service_type='wireless',mapping_state='unknown',source_updated_at=now(),last_synced_at=now());db.add(service);db.flush()
 ticket=Ticket(submission_key=str(uuid4()),digest=crypto.digest('support_recovery','sentinel'),reference='NWO-SUPPORT-RECOVERY',customer_id=account.id,service_id=service.id,status='waiting_technician',priority='normal',revision=2);crypto.initialize(ticket,{'notes':'Synthetic support recovery sentinel'});db.add(ticket);db.flush()
 conv=Conversation(id='00000000-0000-4000-a000-000000000040',token_hash=crypto.digest('support_session',secrets.token_urlsafe(32)),customer_id=account.id,service_id=service.id,ticket_reference=ticket.reference,expires_at=now()+timedelta(minutes=30),verified_at=now(),state='ticket_open',public_snapshot={'evidence_status':'unavailable'},pending=False);crypto.initialize(conv,{'history':[{'role':'customer','text':'Synthetic support recovery sentinel'}]});db.add(conv);db.flush()
 event=Event(conversation_id=conv.id,request_key=str(uuid4()),kind='message',ciphertext=crypto.seal(conv,{'text':'Synthetic preserved transcript'}),processed_at=now());db.add(event)
 from app.customer_support.channel_models import SupportPolicy,SupportBinding,SupportEnvelope,SupportKnowledge
 from app.customer_support.channel_contracts import SupportConfig
 from app.customer_support.channels import protected
 from app.notifications.models import NotificationPlan,NotificationDelivery
 from app.notifications.sms_models import SMSProviderConfig
 from app.models.entities import User
 actor=db.scalar(select(User).where(User.role=='admin'));assert actor
 from app.customer_support.models import InboxState,OnCallState
 from app.customer_support.engine import save_operator
 db.flush();db.add(InboxState(conversation_id=conv.id,user_id=actor.id,read_through=event.id,starred=True))
 db.add(OnCallState(reference=ticket.reference,cycle=2,cycle_at=now(),acknowledged_by=actor.id,acknowledged_at=now()))
 save_operator(conv,{'internal_notes':[{'text':'Synthetic encrypted internal recovery note','actor':actor.id,'at':now().isoformat()}]})
 if not db.get(SMSProviderConfig,'twilio'):
  from app.notifications.sms_contracts import ProviderInput
  cfg=ProviderInput(sender='+14195550101',approved_senders=['+14195550101'],account_sid='AC'+'1'*32,service_id='MG'+'2'*32,callback_url='https://callbacks.example.invalid/callbacks/sms/twilio',registration_reference='SYNTHETIC RECOVERY ONLY').model_dump(exclude={'enabled','recipient_allowlist'})
  cfg['recipient_hashes']=[]
  db.add(SMSProviderConfig(name='twilio',config=cfg,enabled=False))
 db.flush()
 db.add(SupportPolicy(id=1,config=SupportConfig().model_dump(),revision=1))
 db.add(SupportBinding(provider='twilio',number='+14195550103',contact_hash=crypto.digest('recovery_peer','synthetic'),conversation_id=conv.id,ciphertext=protected({'peer':'+14195550199'})))
 plan=NotificationPlan(dedupe_key='support-recovery',kind='support_reply',severity='info',confidence='synthetic',status='approved',target={},evidence={},snapshot={'support_revision':1},fingerprint='0'*64,created_by=actor.id,due_at=now(),message='[Encrypted support content]',slack_payload={});db.add(plan);db.flush()
 delivery=NotificationDelivery(plan_id=plan.id,channel='sms',recipient_key='synthetic-support-recovery',state='reconciliation_required',next_attempt_at=now());db.add(delivery);db.flush()
 db.add(SupportEnvelope(delivery_id=delivery.id,conversation_id=conv.id,source_key='synthetic-recovery-envelope',purpose='reply',provider='twilio',ciphertext=protected({'body':'Synthetic support delivery recovery sentinel','destination':'+14195550199','number':'+14195550103'}),content_hash='0'*64,policy_revision=1,provider_revision=1,control_revision=1,expires_at=now()+timedelta(minutes=5),simulated=True))
 db.add(TicketActivity(reference=ticket.reference,request_key=str(uuid4()),kind='reviewed',actor_id=actor.id,ciphertext=crypto.seal(ticket,{'note':'Synthetic immutable technician recovery sentinel'})))
 db.add(SupportKnowledge(topic='scope',text='Are all your devices affected?',source='Synthetic recovery proof',approved_by=actor.id))
 from app.customer_health.models import HealthServer,HealthBinding,HealthSample,HealthServerSample
 from app.notifications.secrets import seal
 from app.core.config import settings
 health=HealthServer(name='SYN-HEALTH-RECOVERY',contract_profile='node_2_2_202609081854',retention_days=365,consecutive_failures=2,origin='https://shaper.example.invalid',credential=seal(settings.notifications_vault_key_file,'synthetic-recovery-token'),enabled=False,approved=False,status='not_tested');db.add(health);db.flush()
 db.add(HealthBinding(server_id=health.id,circuit_id='synthetic-recovery-circuit',service_id=service.id,approved_by=actor.id,inventory_digest='a'*64))
 db.add(HealthSample(server_id=health.id,circuit_id='synthetic-recovery-circuit',inventory_digest='a'*64,metrics={'throughput_mbps':{'down':12.5,'up':2.5}},evidence_kind='fixture'))
 db.add(HealthServerSample(server_id=health.id,metrics={'drops':{'down':3,'up':0},'ecn_marks':{'down':9,'up':0}},evidence_kind='fixture'))
 from app.models.entities import UISPServer
 from app.notifications.models import NotificationCredential
 db.add(UISPServer(id='recovery-source',name='Synthetic UISP recovery',origin='https://uisp-recovery.example.invalid',enabled=False,interval_seconds=300,max_items=1000,site_mappings={},revision=1,updated_by=actor.id))
 db.add(NotificationCredential(provider='uisp.server.recovery-source',ciphertext=seal(settings.notifications_vault_key_file,'synthetic-uisp-recovery-token')))
 from app.customers.powercode_models import PowercodeConnection,PowercodeObservation
 from app.customers.private_fields import seal as private_seal
 from sqlalchemy import text
 pc=PowercodeConnection(id=1,source_key='00000000-0000-4000-a000-000000000048',endpoint='https://powercode.example.invalid:444',allowed_origin='https://powercode.example.invalid:444',auth_method='powercode_v2_key_only',emergency_disabled=True,updated_by=actor.id,native_options={'server_timezone':'UTC','address':'10.254.0.2'},native_state={'evidence_kind':'fixture'});db.add(pc)
 db.add(NotificationCredential(provider='powercode',ciphertext=seal(settings.notifications_vault_key_file,'synthetic-powercode-recovery-key')))
 from app.customers.powercode_evidence import digest as evidence_digest
 observation=PowercodeObservation(source_key=pc.source_key,kind='ticket',external_id='100',customer_id=account.id,service_id=service.id,ticket_key=ticket.submission_key,review_state='administrator_reviewed',evidence_kind='fixture')
 payload={'Summary':'Synthetic Powercode encrypted recovery sentinel','TicketID':100}
 crypto.initialize(observation,payload);observation.digest=evidence_digest(observation,payload);db.add(observation)
 db.flush()
 from app.notifications.sms_identity import contact_hash
 db.execute(text('UPDATE customer_accounts SET name=:name,phone=:phone,phone_identity=:identity WHERE id=:id'),{'id':account.id,'name':private_seal('customer.name','Synthetic support recovery'),'phone':private_seal('customer.phone','+14195550199'),'identity':contact_hash('+14195550199')})
 db.commit()
'''
PROBE = '''
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import entities  # register every canonical foreign-key target before flush
from app.signup import crypto
from app.customer_support.models import Conversation,Ticket,Event,TicketActivity
from sqlalchemy import text
from app.customers.models import CustomerService
with SessionLocal() as db:
 conv=db.get(Conversation,'00000000-0000-4000-a000-000000000040');assert conv and conv.verified_at and not conv.pending
 assert crypto.unseal(conv,conv.pii_ciphertext)['history'][0]['text']=='Synthetic support recovery sentinel'
 ticket=db.scalar(select(Ticket).where(Ticket.reference=='NWO-SUPPORT-RECOVERY'));assert ticket and ticket.service_id==conv.service_id and ticket.customer_id==conv.customer_id
 assert db.get(CustomerService,conv.service_id).customer_id==conv.customer_id
 assert crypto.unseal(ticket,ticket.pii_ciphertext)['notes']=='Synthetic support recovery sentinel'
 assert ticket.status=='waiting_technician' and ticket.revision==2
 activity=db.scalar(select(TicketActivity).where(TicketActivity.reference==ticket.reference));assert activity and crypto.unseal(ticket,activity.ciphertext)['note']=='Synthetic immutable technician recovery sentinel'
 assert db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_trigger WHERE tgname='support_activity_immutable' AND tgenabled='O')"))
 assert not db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure('public.noc_support_public_options()') AND a.grantee=0 AND a.privilege_type='EXECUTE')"))
 event=db.scalar(select(Event).where(Event.conversation_id==conv.id));assert event.processed_at and crypto.unseal(conv,event.ciphertext)['text']=='Synthetic preserved transcript'
 from app.customer_support.models import InboxState,OnCallState
 from app.customer_support.engine import operator_data
 inbox=db.scalar(select(InboxState).where(InboxState.conversation_id==conv.id));assert inbox and inbox.starred and inbox.read_through==event.id
 oncall=db.get(OnCallState,ticket.reference);assert oncall and oncall.cycle==2 and oncall.acknowledged_by==inbox.user_id and oncall.acknowledged_at
 assert operator_data(conv)['internal_notes'][0]['text']=='Synthetic encrypted internal recovery note'
 assert 'Synthetic encrypted internal recovery note' not in conv.operator_ciphertext
 for private_table in ['support_inbox_state','support_oncall_state']:
  assert not db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_class p CROSS JOIN LATERAL aclexplode(COALESCE(p.relacl,acldefault('r',p.relowner))) a WHERE p.oid=to_regclass(:table) AND a.grantee=0)"),{'table':'public.'+private_table})
 from app.customer_support.channel_models import SupportBinding,SupportEnvelope,SupportPolicy,SupportKnowledge
 from app.customer_support.channels import unlock
 from app.notifications.models import NotificationDelivery
 binding=db.scalar(select(SupportBinding).where(SupportBinding.conversation_id==conv.id));assert binding and unlock(binding.ciphertext)['peer']=='+14195550199'
 envelope=db.scalar(select(SupportEnvelope).where(SupportEnvelope.source_key=='synthetic-recovery-envelope'));assert envelope and envelope.conversation_id==conv.id and unlock(envelope.ciphertext)['body']=='Synthetic support delivery recovery sentinel'
 assert db.get(NotificationDelivery,envelope.delivery_id).state=='reconciliation_required'
 policy=db.get(SupportPolicy,1);assert policy and policy.config['emergency_disabled'] and not policy.config['enabled']
 assert db.scalar(select(SupportKnowledge).where(SupportKnowledge.source=='Synthetic recovery proof'))
 assert db.scalar(text("SELECT has_function_privilege(current_user,'public.noc_support_verify(text,text)','EXECUTE')"))
 assert not db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure('public.noc_support_verify(text,text)') AND a.grantee=0 AND a.privilege_type='EXECUTE')"))
# Stable completion marker consumed by independent second-host recovery.
print('Encrypted support conversation, ticket, verification and canonical links preserved')
print('Encrypted support channel binding, quarantined outbox and approved knowledge preserved')
print('Support lifecycle, immutable encrypted technician history and public-options ACL preserved')

from app.customer_health.models import HealthServer,HealthBinding,HealthSample,HealthServerSample
from app.notifications.secrets import unseal
from app.core.config import settings
with SessionLocal() as db:
 health=db.scalar(select(HealthServer).where(HealthServer.name=='SYN-HEALTH-RECOVERY'));assert health and not health.enabled and not health.approved
 assert health.contract_profile=='node_2_2_202609081854' and health.retention_days==365 and health.consecutive_failures==2
 assert unseal(settings.notifications_vault_key_file,health.credential)=='synthetic-recovery-token'
 binding=db.scalar(select(HealthBinding).where(HealthBinding.server_id==health.id));assert binding and binding.inventory_digest=='a'*64
 sample=db.scalar(select(HealthSample).where(HealthSample.server_id==health.id));assert sample and sample.metrics['throughput_mbps']['down']==12.5 and sample.evidence_kind=='fixture'
 server_sample=db.scalar(select(HealthServerSample).where(HealthServerSample.server_id==health.id));assert server_sample and server_sample.metrics['drops']['down']==3 and server_sample.evidence_kind=='fixture'
 assert db.get(CustomerService,binding.service_id).external_id=='SYN-SUPPORT-SERVICE-RECOVERY'
print('Customer health bindings, synthetic history and encrypted shaper credential preserved disabled')
from app.models.entities import UISPServer
from app.notifications.models import NotificationCredential
with SessionLocal() as db:
 source=db.get(UISPServer,'recovery-source');assert source and source.origin=='https://uisp-recovery.example.invalid' and source.revision==1
 assert not source.enabled and not source.approved_fingerprint and not settings.uisp_servers_enabled
 credential=db.scalar(select(NotificationCredential).where(NotificationCredential.provider=='uisp.server.recovery-source'));assert credential
 assert unseal(settings.notifications_vault_key_file,credential.ciphertext)=='synthetic-uisp-recovery-token'
print('Independent UISP source and encrypted credential preserved disabled')
from app.customers.powercode_models import PowercodeConnection,PowercodeObservation
from app.customers.models import CustomerAccount
with SessionLocal() as db:
 pc=db.get(PowercodeConnection,1);assert pc and pc.emergency_disabled and pc.auth_method=='powercode_v2_key_only'
 assert not settings.powercode_native_enabled and pc.source_key=='00000000-0000-4000-a000-000000000048'
 assert pc.native_options['server_timezone']=='UTC' and pc.native_state['evidence_kind']=='fixture'
 credential=db.get(NotificationCredential,'powercode');assert credential and unseal(settings.notifications_vault_key_file,credential.ciphertext)=='synthetic-powercode-recovery-key'
 evidence=db.get(PowercodeObservation,(pc.source_key,'ticket','100'));assert evidence and evidence.evidence_kind=='fixture'
 from app.customers.powercode_evidence import read as read_evidence
 assert read_evidence(evidence)['Summary']=='Synthetic Powercode encrypted recovery sentinel'
 assert db.get(Ticket,evidence.ticket_key).customer_id==evidence.customer_id
 account=db.get(CustomerAccount,evidence.customer_id);assert account.name=='Synthetic support recovery' and account.phone=='+14195550199'
 from app.notifications.sms_identity import contact_hash
 assert account.phone_identity==contact_hash('+14195550199')
 assert db.scalar(text('SELECT name FROM customer_accounts WHERE id=:id'),{'id':account.id}).startswith('nocpii1:')
 assert not db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_class p CROSS JOIN LATERAL aclexplode(COALESCE(p.relacl,acldefault('r',p.relowner))) a WHERE p.oid=to_regclass('public.powercode_observations') AND a.grantee=0)"))
print('Powercode encrypted evidence, canonical private fields, ticket links and read-only disabled profile preserved')
'''
