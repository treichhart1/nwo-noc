"""Reviewed business-number routes and staff scope; no new inbox or queue."""
from sqlalchemy import select, exists, and_, or_
from .channel_models import SupportBinding


def configured(cfg):
    routes={(r.provider,r.number):r for r in cfg.phone_routes if r.enabled}
    # Explicit route rules take precedence, including a disabled rule (revocation).
    explicit={(r.provider,r.number) for r in cfg.phone_routes}
    return routes,explicit


def registration_status(cfg,provider,number):
    records=[r for r in cfg.registration_records if r.provider==provider and r.number==number]
    return records[-1].status if records else None


def route(cfg,provider,number):
    if registration_status(cfg,provider,number) in {"rejected","suspended","withdrawn"}:return None
    routes,explicit=configured(cfg)
    if (provider,number) in explicit:
        return routes.get((provider,number)) if registration_status(cfg,provider,number)=="approved" else None
    if cfg.numbers.get(provider)==number:
        from .channel_contracts import PhoneRoute
        return PhoneRoute(provider=provider,number=number,legacy_staff_access=True)
    return None


def destination(db,c,cfg):
    bindings=list(db.scalars(select(SupportBinding).where(SupportBinding.conversation_id==c.id,SupportBinding.ciphertext!='').limit(2)))
    if len(bindings)>1:raise ValueError('Ambiguous support-number association requires staff review')
    if bindings:
        b=bindings[0]
        if not route(cfg,b.provider,b.number):raise ValueError('Support number disabled or removed')
        return b.provider,b.number
    number=cfg.numbers.get(cfg.provider)
    if not route(cfg,cfg.provider,number):raise ValueError('Default support number unavailable')
    return cfg.provider,number


def scope(db,user,conversation_model):
    if user.role=='admin':return []
    from .channels import policy
    cfg=policy(db)[1];routes,explicit=configured(cfg)
    allowed=[]
    for r in routes.values():
        if user.id in r.staff_ids and route(cfg,r.provider,r.number):allowed.append((r.provider,r.number))
    for provider,number in cfg.numbers.items():
        if (provider,number) not in explicit and route(cfg,provider,number):allowed.append((provider,number))
    recognized=or_(*(and_(SupportBinding.provider==p,SupportBinding.number==n) for p,n in allowed)) if allowed else False
    # A revoked or unknown number fails closed; an additional allowed binding cannot bypass it.
    return [~exists(select(SupportBinding.id).where(SupportBinding.conversation_id==conversation_model.id,SupportBinding.ciphertext!='',~recognized if recognized is not False else True))]


def ticket_scope(db,user,ticket_model):
    from .models import Conversation
    denied=scope(db,user,Conversation)
    if not denied:return []
    return [~exists(select(Conversation.id).where(Conversation.ticket_reference==ticket_model.reference,~and_(*denied)))]
