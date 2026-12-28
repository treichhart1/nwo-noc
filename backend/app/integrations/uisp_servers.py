"""Independent approved UISP sources over existing health, vault and inventory.

No vendor API additions. Approval is persistent until configuration/credential
change or explicit revocation; it is not production-release authorization.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import select, func, text
from app.core.config import settings
from app.core.host_scope import signed_source
from app.models.entities import UISPServer, Integration, IntegrationBinding, Site, AuditLog
from app.notifications.models import NotificationCredential
from app.notifications.secrets import seal, unseal
from app.integrations.read_only import IntegrationFailure, origin, ERROR_CODES
from app.integrations.uisp import UISPConnection, sync_uisp, get_integration


class ServerInput(BaseModel):
    model_config=ConfigDict(extra='forbid',hide_input_in_errors=True)
    name: str = Field(min_length=1,max_length=80)
    origin: str = Field(max_length=300)
    enabled: bool = Field(False,strict=True)
    interval_seconds: int = Field(300,ge=300,le=86400,strict=True)
    max_items: int = Field(1000,ge=1,le=2500,strict=True)
    site_mappings: dict[str,int] = Field(default_factory=dict,max_length=256)

    @field_validator('name')
    @classmethod
    def printable(cls,value):
        if value!=value.strip() or any(ord(c)<32 or ord(c)==127 for c in value):raise ValueError('Printable nonempty label required')
        return value

    @field_validator('origin')
    @classmethod
    def endpoint(cls,value):
        try:return origin(value)
        except IntegrationFailure:raise ValueError('Exact verified HTTPS origin required') from None

    @field_validator('site_mappings',mode='before')
    @classmethod
    def mappings(cls,value):
        if not isinstance(value,dict) or any(not isinstance(k,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,120}',k) or type(v) is not int or v<1 for k,v in value.items()):
            raise ValueError('Explicit source-site to canonical-site mappings required')
        return value


class TokenInput(BaseModel):
    model_config=ConfigDict(extra='forbid',hide_input_in_errors=True)
    token: SecretStr = Field(repr=False)


class ApprovalInput(BaseModel):
    model_config=ConfigDict(extra='forbid',hide_input_in_errors=True)
    confirm: bool = Field(False,strict=True)
    fingerprint: str = Field(pattern=r'^[a-f0-9]{64}$')
    reference: str = Field(min_length=3,max_length=160,pattern=r'^[A-Za-z0-9_.:/ -]+$')


def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-z][a-z0-9-]{0,23}',value) or value in {'legacy','uisp'}:
        raise ValueError('Stable UISP server ID required; legacy source is reserved')
    return value


def namespace(value):return 'uisp:'+identifier(value)
def credential_key(value):return 'uisp.server.'+identifier(value)


def admin(actor):
    if not actor or not actor.is_active or actor.role!='admin':raise PermissionError('Active administrator required')


def get(db,id):
    row=db.get(UISPServer,identifier(id))
    if row is None:raise LookupError('UISP server not found')
    return row


def event(db,actor,action,id):
    db.add(AuditLog(user_id=actor.id,action='integration.uisp.'+action,entity_type='integration',entity_id=namespace(id),details={'read_only':True}))


def credential(db,id):
    return db.scalar(select(NotificationCredential).where(NotificationCredential.provider==credential_key(id)).execution_options(populate_existing=True))


def fingerprint(db,row):
    value={k:getattr(row,k) for k in ('id','name','origin','enabled','interval_seconds','max_items','site_mappings','revision')}
    secret=credential(db,row.id)
    value['ciphertext_sha256']=hashlib.sha256(secret.ciphertext.encode()).hexdigest() if secret else None
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def configure(db,id,value,actor):
    admin(actor);identifier(id)
    value=ServerInput.model_validate(value).model_dump()
    if db.get_bind().dialect.name=='postgresql':db.execute(text('SELECT pg_advisory_xact_lock(860002)'))
    if settings.uisp_base_url and origin(settings.uisp_base_url)==value['origin']:
        raise ValueError('Existing legacy UISP origin must retain its original identity; do not enroll it twice')
    other=db.scalar(select(UISPServer.id).where(UISPServer.origin==value['origin'],UISPServer.id!=id))
    if other:raise ValueError('UISP origin already belongs to another source')
    row=db.get(UISPServer,id)
    if row is None:
        if db.scalar(select(func.count()).select_from(UISPServer))>=8:raise ValueError('Maximum eight independent UISP sources')
    for external,site_id in value['site_mappings'].items():
        if db.get(Site,site_id) is None:raise ValueError('Reviewed canonical site not found')
        binding=db.scalar(select(IntegrationBinding).where(IntegrationBinding.integration==namespace(id),IntegrationBinding.kind=='site',IntegrationBinding.external_id==external))
        if binding and binding.site_id!=site_id:raise ValueError('Existing site association requires separately reviewed reconciliation')
    if row is None:
        if db.scalar(select(Integration).where(Integration.name==namespace(id))) is None:db.add(Integration(name=namespace(id)))
        row=UISPServer(id=id,updated_by=actor.id,revision=1,**value);db.add(row)
    else:
        for key,item in value.items():setattr(row,key,item)
        row.revision+=1
    row.updated_by=actor.id;row.approved_fingerprint=None;row.approval_reference=None
    db.flush();event(db,actor,'configuration',id);db.commit()
    return view(db,row)


def store_token(db,id,value,actor):
    admin(actor);row=get(db,id);value=TokenInput.model_validate(value).token.get_secret_value()
    if not 1<=len(value)<=4096 or any(ord(c)<33 or ord(c)>126 for c in value):raise ValueError('Bounded printable ASCII read-only token required')
    try:encrypted=seal(settings.notifications_vault_key_file,value)
    except (OSError,ValueError):raise ValueError('Private credential key unavailable; retain independent key custody') from None
    stored=credential(db,id)
    if stored:stored.ciphertext=encrypted
    else:db.add(NotificationCredential(provider=credential_key(id),ciphertext=encrypted))
    row.revision+=1;row.approved_fingerprint=None;row.approval_reference=None;row.updated_by=actor.id
    event(db,actor,'credential',id);db.commit()
    return view(db,row)


def host_enabled(endpoint=None):
    enabled=bool(settings.uisp_servers_enabled and settings.integrations_admin_approved and not settings.offline_mode and settings.uisp_verify_tls)
    if not enabled:return False
    try:return endpoint is None or origin(endpoint) in {origin(v) for v in settings.uisp_allowed_origins.split(',') if v}
    except IntegrationFailure:return False


def approve(db,id,value,actor):
    admin(actor);row=get(db,id);body=ApprovalInput.model_validate(value)
    if not body.confirm or body.reference!=body.reference.strip() or len(body.reference.strip())<3 or 'REPLACE' in body.reference or not (host_enabled(row.origin) or signed_source('uisp',row.origin)) or not row.enabled or credential(db,id) is None:
        raise ValueError('Separate host and exact-server read-only authorization required')
    current=fingerprint(db,row)
    if body.fingerprint!=current:raise ValueError('Configuration or credential changed; review the current fingerprint')
    # Verify key/ciphertext locally; never turn a failed decrypt into a connection.
    try:unseal(settings.notifications_vault_key_file,credential(db,id).ciphertext)
    except (OSError,ValueError):raise ValueError('Private credential key unavailable') from None
    row.approved_fingerprint=current;row.approval_reference=body.reference;row.updated_by=actor.id
    event(db,actor,'authorization',id);db.commit();return view(db,row)


def revoke(db,id,actor):
    admin(actor);row=get(db,id);row.enabled=False;row.approved_fingerprint=None;row.approval_reference=None
    row.revision+=1;row.updated_by=actor.id;event(db,actor,'revocation',id);db.commit()
    return view(db,row)


def view(db,row):
    health=db.scalar(select(Integration).where(Integration.name==namespace(row.id)))
    success=health.last_success_at if health else None
    now=datetime.now(timezone.utc)
    if success and success.tzinfo is None:success=success.replace(tzinfo=timezone.utc)
    return {k:getattr(row,k) for k in ('id','name','origin','enabled','interval_seconds','max_items','site_mappings','revision')} | {
        'source':namespace(row.id),'fingerprint':fingerprint(db,row),'credential_configured':credential(db,row.id) is not None,
        'authorized':bool(row.approved_fingerprint and row.approved_fingerprint==fingerprint(db,row)),
        'host_enabled':host_enabled(row.origin) or signed_source('uisp',row.origin),'read_only':True,'last_success_at':success,
        'last_attempt_at':health.last_attempt_at if health else None,'state':health.status if health else 'not_synchronized',
        'last_error':health.last_error if health and health.last_error in ERROR_CODES else 'sync_failed' if health and health.last_error else None,'imported_count':health.last_item_count if health else 0,
        'received_count':health.last_received_count if health else 0,'skipped_count':health.last_skipped_count if health else 0,
        'stale':success is None or success>now or success<now-timedelta(seconds=2*row.interval_seconds)}


def list_servers(db):return [view(db,row) for row in db.scalars(select(UISPServer).order_by(UISPServer.id).limit(8))]


def sync_server(db,id,*,transport=None,now=None):
    row=get(db,id)
    expected=fingerprint(db,row)
    def check():
        db.refresh(row)
        if not host_enabled(row.origin) or not row.enabled or not row.approved_fingerprint or row.approved_fingerprint!=expected or fingerprint(db,row)!=expected:
            raise IntegrationFailure('disabled')
    check()
    try:token=unseal(settings.notifications_vault_key_file,credential(db,id).ciphertext)
    except (OSError,ValueError,AttributeError):
        health=get_integration(db,namespace(id));health.status='error';health.last_attempt_at=now or datetime.now(timezone.utc);health.last_error='configuration_invalid';db.commit()
        raise IntegrationFailure('configuration_invalid') from None
    connection=UISPConnection(namespace(id),row.origin,token,row.site_mappings,row.max_items,row.interval_seconds)
    return sync_uisp(db,transport=transport,now=now,evaluate_alerts=True,connection=connection,authorization_check=check)


def sync_sources(db,*,now=None,transports=None,respect_intervals=False,include_legacy=True):
    observation_clock=now
    now=now or datetime.now(timezone.utc);results=[]
    if settings.offline_mode or not settings.integrations_admin_approved:raise IntegrationFailure('disabled')
    sources=['uisp'] if settings.uisp_enabled and include_legacy else []
    if settings.uisp_servers_enabled:
        sources += [row.id for row in db.scalars(select(UISPServer).where(UISPServer.enabled.is_(True),UISPServer.approved_fingerprint.is_not(None)).order_by(UISPServer.id).limit(8))]
    for id in sources:
        source='uisp' if id=='uisp' else namespace(id)
        if respect_intervals:
            state=db.scalar(select(Integration).where(Integration.name==source))
            interval=max(settings.uisp_sync_interval_seconds,60) if id=='uisp' else get(db,id).interval_seconds
            last=state.last_attempt_at if state else None
            if last and last.tzinfo is None:last=last.replace(tzinfo=timezone.utc)
            if last and last>now-timedelta(seconds=interval):continue
        try:
            transport=(transports or {}).get(id)
            result=sync_uisp(db,transport=transport,now=observation_clock) if id=='uisp' else sync_server(db,id,transport=transport,now=observation_clock)
            results.append({'source':source,**result})
        except Exception as exc:
            code=exc.code if isinstance(exc,IntegrationFailure) else 'sync_failed'
            db.rollback();results.append({'source':source,'ok':False,'error_code':code,'imported':0})
    if not sources:raise IntegrationFailure('disabled')
    return {'ok':all(r['ok'] for r in results),'imported':sum(r['imported'] for r in results),'failed_sources':sum(not r['ok'] for r in results),'sources':results}
