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
