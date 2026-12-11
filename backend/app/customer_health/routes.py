from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import select, func, text
from app.api.deps import require_admin
from app.core.database import get_db
from app.core.config import settings
from app.customers.routes import customer_operator
from app.customers.models import CustomerService,CustomerAccount
from app.models.entities import AuditLog
from app.integrations.read_only import origin, IntegrationFailure
from app.notifications.secrets import seal
from .models import HealthServer,HealthBinding,HealthSample,HealthServerSample,now
from . import service

router=APIRouter(prefix='/api/customer-health',tags=['Private Customer Health'],dependencies=[Depends(customer_operator)])


class ServerInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9 ._-]+$')
    origin:str=Field(max_length=255)
    api_key:SecretStr|None=Field(default=None,repr=False,max_length=4096)
    enabled:bool=False
    approved:bool=False
    interval_seconds:int=Field(default=300,ge=60,le=3600)
    stale_seconds:int=Field(default=600,ge=60,le=7200)
    reviewed_circuit_cap:int=Field(default=1000,ge=1,le=10000)
    entitlement_note:str=Field(default='Operator review required',max_length=255)


class BindingInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    circuit_id:str=Field(min_length=1,max_length=120)
    service_id:int=Field(gt=0)
    inventory_digest:str=Field(pattern=r'^[a-f0-9]{64}$')

    @field_validator('circuit_id')
    @classmethod
    def printable_id(cls,value):
        if any(ord(c)<32 for c in value):
            raise ValueError('Printable opaque identifier required')
        return value


def server_view(row):
    fields=('id','name','origin','enabled','approved','interval_seconds','stale_seconds','reviewed_circuit_cap','entitlement_note','version','status','last_error','last_attempt_at','last_success_at','circuit_count','queue_totals')
    return {k:getattr(row,k) for k in fields}|{'credential_configured':bool(row.credential),'api_entitlement':'key_only_v3_contract','dataplane_entitlement':'operator_review_required'}


def server_get(db,server_id,*,lock=False):
    query=select(HealthServer).where(HealthServer.id==server_id)
    row=db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise HTTPException(404,'Health server unavailable')
    return row


@router.get('/servers')
def servers(db=Depends(get_db),user=Depends(require_admin)):
    return {'servers':[server_view(r) for r in db.scalars(select(HealthServer).order_by(HealthServer.id).limit(10))],'live_collection_enabled':settings.libreqos_enabled and settings.integrations_admin_approved and not settings.offline_mode}


@router.put('/servers/{server_id}')
def configure(server_id:int,body:ServerInput,db=Depends(get_db),user=Depends(require_admin)):
    try:
        if db.get_bind().dialect.name=='postgresql':
            db.execute(text('SELECT pg_advisory_xact_lock(139002)'))
        endpoint=origin(body.origin)
        allowed={origin(v) for v in settings.libreqos_allowed_origins.split(',') if v}
        if endpoint not in allowed or not 0<=server_id<=1000000 or body.stale_seconds<body.interval_seconds:
            raise ValueError('Invalid approved endpoint or bounds')
        row=server_get(db,server_id,lock=True) if server_id else HealthServer()
        if server_id and body.enabled and db.scalar(select(func.count()).select_from(HealthBinding).where(HealthBinding.server_id==server_id))>body.reviewed_circuit_cap:
            raise ValueError('Reviewed binding capacity is below the existing registry')
        if not server_id and db.scalar(select(func.count()).select_from(HealthServer))>=10:
            raise ValueError('Ten shapers maximum')
        if server_id and row.origin!=endpoint and db.scalar(select(HealthBinding.id).where(HealthBinding.server_id==server_id).limit(1)):
            raise ValueError('Create a separate reviewed shaper identity instead of reusing bindings')
        if body.api_key is not None:
            row.credential=seal(settings.notifications_vault_key_file,body.api_key.get_secret_value())
        elif not row.credential:
            raise ValueError('Private API credential required')
        if (body.approved or body.enabled) and body.entitlement_note=='Operator review required':
            raise ValueError('Review dataplane entitlement independently')
        for key,value in body.model_dump(exclude={'api_key','origin'}).items():
            setattr(row,key,value)
        row.origin=endpoint;row.status='not_tested';row.last_success_at=None
        db.add(row);db.flush()
        db.add(AuditLog(user_id=user.id,action='customer_health.configure',entity_type='health_server',entity_id=str(row.id),details={'enabled':row.enabled,'approved':row.approved}))
        result=server_view(row);db.commit();return result
    except (ValueError,IntegrationFailure,OSError):
        db.rollback();raise HTTPException(422,'Require allowlisted HTTPS origin, private vault key, valid bounds and independently reviewed entitlement') from None


@router.post('/servers/{server_id}/test')
def test_connection(server_id:int,db=Depends(get_db),user=Depends(require_admin)):
    try:
        server_get(db,server_id)
        result=service.poll(db,server_id);db.commit();return result
    except IntegrationFailure as error:
        db.rollback();raise HTTPException(409,error.code) from None


@router.get('/servers/{server_id}/history')
def server_history(server_id:int,db=Depends(get_db),user=Depends(require_admin)):
    server_get(db,server_id)
    samples=list(db.scalars(select(HealthServerSample).where(HealthServerSample.server_id==server_id).order_by(HealthServerSample.observed_at.desc()).limit(100)))
    return {'scope':'server_totals_not_customer','samples':[{'at':r.observed_at,'metrics':r.metrics,'evidence_kind':r.evidence_kind} for r in samples]}


@router.put('/servers/{server_id}/bindings')
def bind(server_id:int,body:BindingInput,db=Depends(get_db),user=Depends(require_admin)):
    server=server_get(db,server_id,lock=True)
    canonical=db.scalar(select(CustomerService).where(CustomerService.id==body.service_id).with_for_update())
    if not canonical or canonical.source_deleted_at or canonical.mapping_state!='verified':
        raise HTTPException(409,'Verified canonical service required; ambiguous association refused')
    row=db.scalar(select(HealthBinding).where(HealthBinding.server_id==server_id,HealthBinding.circuit_id==body.circuit_id))
    if row and row.service_id!=body.service_id:
        raise HTTPException(409,'Circuit already associated; investigated reassignment required')
    if row is None:
        if db.scalar(select(func.count()).select_from(HealthBinding).where(HealthBinding.server_id==server_id))>=server.reviewed_circuit_cap:
            raise HTTPException(409,'Reviewed server binding capacity reached; review associations and entitlement before expansion')
        if db.scalar(select(func.count()).select_from(HealthBinding).where(HealthBinding.service_id==body.service_id))>=10:
            raise HTTPException(409,'Ten separately reviewed circuit bindings per service maximum')
        row=HealthBinding(server_id=server_id,circuit_id=body.circuit_id,service_id=body.service_id)
    row.approved_by=user.id;row.approved_at=now();row.inventory_digest=body.inventory_digest
    db.add(row);db.add(AuditLog(user_id=user.id,action='customer_health.binding_review',entity_type='customer_service',entity_id=str(body.service_id),details={'server_id':server_id,'read_only':True}));db.commit()
    return {'status':'reviewed','service_id':body.service_id}


@router.get('')
def center(offset:int=Query(0,ge=0,le=100000),limit:int=Query(50,ge=1,le=100),site_id:int|None=Query(None,gt=0),device_id:int|None=Query(None,gt=0),attention_only:bool=False,db=Depends(get_db)):
    return {'items':service.fleet(db,offset=offset,limit=limit,site_id=site_id,device_id=device_id,attention_only=attention_only),'offset':offset,'limit':limit,'scope':'private_canonical_services'}


@router.get('/summary')
def summary(site_id:int|None=Query(None,gt=0),device_id:int|None=Query(None,gt=0),db=Depends(get_db)):
    return service.summary(db,site_id=site_id,device_id=device_id)


@router.get('/services/{service_id}')
def profile(service_id:int,db=Depends(get_db)):
    canonical=db.get(CustomerService,service_id)
    account=db.get(CustomerAccount,canonical.customer_id) if canonical else None
    if not canonical or not account or account.source_deleted_at or canonical.source_deleted_at:
        raise HTTPException(404,'Service unavailable')
    from app.customer_support.diagnostics import collect
    _,private=collect(db,canonical.customer_id,service_id)
    health=private['libreqos'] if 'libreqos' in private else service.evidence(db,service_id)
    return {'service_id':service_id,'customer_id':canonical.customer_id,'libreqos':health,'network_evidence':private}


@router.post('/services/{service_id}/ticket-preparation')
def prepare_ticket(service_id:int,db=Depends(get_db),user=Depends(customer_operator)):
    try:
        result=service.ticket_preparation(db,service_id)
        db.add(AuditLog(user_id=user.id,action='customer_health.ticket_preview',entity_type='customer_service',entity_id=str(service_id),details={'ticket_created':False}));db.commit()
        return result
    except ValueError:
        db.rollback();raise HTTPException(409,'Verified service mapping required') from None


@router.get('/services/{service_id}/history')
def history(service_id:int,before:datetime|None=None,db=Depends(get_db)):
    if before is not None and before.tzinfo is None:
        raise HTTPException(422,'Timezone-aware history cursor required')
    canonical=db.get(CustomerService,service_id)
    account=db.get(CustomerAccount,canonical.customer_id) if canonical else None
    if not canonical or not account or account.source_deleted_at or canonical.source_deleted_at:
        raise HTTPException(404,'Service unavailable')
    rows=db.execute(select(HealthBinding.server_id,HealthBinding.circuit_id).where(HealthBinding.service_id==service_id).limit(10)).all()
    output=[]
    for server_id,circuit_id in rows:
        query=select(HealthSample).where(HealthSample.server_id==server_id,HealthSample.circuit_id==circuit_id)
        if before:
            query=query.where(HealthSample.observed_at<before)
        samples=list(db.scalars(query.order_by(HealthSample.observed_at.desc()).limit(100)))
        output.append({'server_id':server_id,'circuit_id':circuit_id,'samples':[{'at':r.observed_at,'metrics':r.metrics,'evidence_kind':r.evidence_kind} for r in samples]})
    return {'series':output,'page_limit_per_circuit':100,'retention_days':30}
