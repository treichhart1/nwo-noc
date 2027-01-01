"""Signed synthetic multi-number routing; no live accounts or provider calls."""
from types import SimpleNamespace
import pytest
from fastapi import HTTPException,Response
from app.customer_support.channel_contracts import SupportConfig,PhoneRoute,RegistrationRecord
from app.customer_support.channel_models import SupportPolicy,SupportInbound,SupportBinding
from app.customer_support.models import Conversation
from app.customer_support import channels
from app.customer_support.routes import scoped,conversations
from app.customer_support.numbers import destination,route
from app.notifications.sms_models import SMSProviderConfig
from test_support_channels import configured,pg_database,context,inbound,NUMBER
OTHER='+14195550104'

def configure(db,ids,staff=(),purpose='support'):
    p=db.get(SupportPolicy,1);cfg=SupportConfig.model_validate(p.config).model_copy(update={'phone_routes':[PhoneRoute(provider='twilio',number=OTHER,purpose=purpose,enabled=True,staff_ids=list(staff))]})
    cfg.registration_records=[RegistrationRecord(id=__import__('uuid').uuid4(),provider='twilio',number=OTHER,scheme='a2p_10dlc',status='approved',evidence_reference='Synthetic isolated provider review only',observed_at=__import__('app.customer_support.models',fromlist=['now']).now())]
    p.config=cfg.model_dump(mode='json')
    provider=db.get(SMSProviderConfig,'twilio');provider.config={**provider.config,'support_senders':[NUMBER,OTHER],'approved_senders':[NUMBER,OTHER]}
    return cfg

@pytest.mark.parametrize('mutation',[{'number':'bad'},{'staff_ids':[0]},{'staff_ids':[1,1]},{'legacy_staff_access':True}])
def test_invalid_routes(mutation):
    with pytest.raises(ValueError):SupportConfig(phone_routes=[{'provider':'twilio','number':OTHER,**mutation}])

def test_distinct_numbers_and_staff_scope(configured,monkeypatch):
    import test_support_channels
    f,ids=configured
    with f.begin() as db:configure(db,ids)
    a=inbound(f,'I need support')
    with f.begin() as db:assert channels.process_inbound(db)
    monkeypatch.setattr(test_support_channels,'NUMBER',OTHER)
    b=inbound(f,'I need support')
    with f.begin() as db:
        assert channels.process_inbound(db)
        first=db.scalar(__import__('sqlalchemy').select(SupportBinding.conversation_id).where(SupportBinding.number==NUMBER));second=db.scalar(__import__('sqlalchemy').select(SupportBinding.conversation_id).where(SupportBinding.number==OTHER))
        assert first!=second
        admin=SimpleNamespace(id=ids['user'],role='admin');operator=SimpleNamespace(id=ids['user'],role='operator')
        assert scoped(db,second,admin).id==second
        with pytest.raises(HTTPException) as error:scoped(db,second,operator)
        assert error.value.status_code==404
        assert second not in [r['id'] for r in conversations(Response(),0,db,operator)['items']]
        configure(db,ids,[ids['user']]);db.flush();assert scoped(db,second,operator).id==second
        assert destination(db,db.get(Conversation,second),channels.policy(db)[1])==('twilio',OTHER)
        configure(db,ids);db.flush()
        with pytest.raises(HTTPException):scoped(db,second,operator)

@pytest.mark.parametrize('purpose',['sales','emergency'])
def test_human_only_number(configured,monkeypatch,purpose):
    import test_support_channels
    f,ids=configured
    with f.begin() as db:configure(db,ids,[ids['user']],purpose)
    monkeypatch.setattr(test_support_channels,'NUMBER',OTHER);result=inbound(f,'I need a person')
    with f.begin() as db:
        assert channels.process_inbound(db)
        c=db.get(Conversation,db.scalar(__import__('sqlalchemy').select(SupportBinding.conversation_id).where(SupportBinding.number==OTHER)))
        assert c.takeover and c.customer_id is None
        assert destination(db,c,channels.policy(db)[1])==('twilio',OTHER)

def test_disabled_route_not_legacy_fallback(configured):
    f,ids=configured
    with f.begin() as db:
        cfg=SupportConfig.model_validate(db.get(SupportPolicy,1).config).model_copy(update={'phone_routes':[PhoneRoute(provider='twilio',number=NUMBER,enabled=False)]})
        assert route(cfg,'twilio',NUMBER) is None
        with pytest.raises(ValueError):destination(db,db.get(Conversation,ids['conversation']),cfg)


def test_handoff_cannot_merge_different_business_number_permissions(configured,monkeypatch):
    """Even a verified customer cannot merge histories across staff ACL boundaries."""
    from sqlalchemy import select,text
    from uuid import uuid4
    from app.customer_support.models import Event,now
    from app.signup import crypto
    import test_support_channels
    f,ids=configured
    def challenge(db,code):
        c=db.get(Conversation,ids['conversation']);c.verified_at=now();c.customer_id=ids['customer'];c.service_id=ids['service'];db.flush()
        assert db.scalar(text('SELECT public.noc_support_handoff(:key,:request,:hash)'),{'key':c.token_hash,'request':str(uuid4()),'hash':crypto.digest('support_handoff',code)})
    with f.begin() as db:
        configure(db,ids)
    inbound(f,'I need support')
    with f.begin() as db:assert channels.process_inbound(db)
    with f.begin() as db:
        # Existing verified binding from an earlier session; do not bypass the public handoff resend cooldown.
        binding=db.scalar(select(SupportBinding).where(SupportBinding.number==NUMBER));binding.conversation_id=ids['conversation'];db.flush()
        challenge(db,'AB12CD34EF56AB79')
    monkeypatch.setattr(test_support_channels,'NUMBER',OTHER)
    inbound(f,'LINK AB12CD34EF56AB79')
    with f.begin() as db:
        assert channels.process_inbound(db)
        other=db.scalar(select(SupportBinding).where(SupportBinding.number==OTHER))
        assert other.conversation_id!=ids['conversation']
        assert db.get(Conversation,other.conversation_id).customer_id is None
        assert db.scalar(select(SupportInbound).where(SupportInbound.outcome=='handoff_rejected'))
        assert db.scalar(select(Event).where(Event.digest==crypto.digest('support_handoff','AB12CD34EF56AB79'))).processed_at is None


def test_registration_suspension_revokes_staff_inbox_scope(configured,monkeypatch):
    from sqlalchemy import select
    from uuid import uuid4
    from app.customer_support.models import now
    import test_support_channels
    f,ids=configured
    with f.begin() as db:configure(db,ids,[ids['user']])
    monkeypatch.setattr(test_support_channels,'NUMBER',OTHER)
    inbound(f,'I need staff assistance')
    with f.begin() as db:
        assert channels.process_inbound(db)
        ident=db.scalar(select(SupportBinding.conversation_id).where(SupportBinding.number==OTHER))
        user=SimpleNamespace(id=ids['user'],role='operator')
        assert scoped(db,ident,user).id==ident
        cfg=SupportConfig.model_validate(db.get(SupportPolicy,1).config)
        cfg.registration_records.append(RegistrationRecord(id=uuid4(),provider='twilio',number=OTHER,scheme='a2p_10dlc',status='suspended',evidence_reference='Synthetic provider suspension',observed_at=now()))
        db.get(SupportPolicy,1).config=cfg.model_dump(mode='json');db.flush()
        with pytest.raises(HTTPException) as error:scoped(db,ident,user)
        assert error.value.status_code==404
        assert ident not in [r['id'] for r in conversations(Response(),0,db,user)['items']]
        assert scoped(db,ident,SimpleNamespace(id=ids['user'],role='admin')).id==ident


@pytest.mark.parametrize('provider',['twilio','sendgrid'])
def test_revoked_manual_reply_actor_rechecked_for_every_channel(configured,provider):
    from uuid import uuid4
    from app.models.entities import User
    from app.notifications.email_models import EmailProvider
    from app.customer_support.channel_models import SupportEnvelope
    from app.customer_support import delivery
    f,ids=configured
    with f.begin() as db:
        staff=User(username='manual-reply-'+uuid4().hex,email=uuid4().hex+'@example.invalid',role='operator',password_hash='synthetic',is_active=True);db.add(staff);db.flush()
        if provider=='sendgrid':db.add(EmailProvider(name=provider,config={},revision=1));db.flush()
        c=db.get(Conversation,ids['conversation']);c.takeover=True
        did=channels.enqueue(db,c,source_key='synthetic-manual-'+str(uuid4()),purpose='human',requested_by=staff.id,provider=provider,destination='+14195550100' if provider=='twilio' else 'synthetic@example.invalid',number=NUMBER if provider=='twilio' else None,body='Please contact support for assistance.',simulated=True)
        staff.is_active=False;db.flush()
        with pytest.raises(ValueError,match='Staff number authorization changed'):delivery.check(db,db.get(SupportEnvelope,did),fixture=True)
