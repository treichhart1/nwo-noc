"""Private Powercode administration; every mutation is administrator-only."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from app.api.deps import require_admin
from app.finance.routes import financial_access
from app.core.database import get_db
from app.customers.routes import customer_operator, transaction
from app.customers.models import (
    CustomerAccount,
    CustomerService,
    CustomerSyncRun,
    CustomerSyncState,
)
from app.customers.powercode_models import (
    PowercodePackage,
    PowercodePackageMapping,
    PowercodeProvision,
    PowercodeAttempt,
    PowercodeProvisionEvent,
    PowercodeServiceHistory,
)
from app.customers.powercode_contracts import (
    ConnectionInput,
    CredentialInput,
    MappingInput,
    ProvisionInput,
    DecisionInput,
    ActivationInput,
    STATES,
)
from app.customers import powercode_service as s
from app.equipment.service import view

router = APIRouter(
    prefix="/api/customers/powercode",
    tags=["Private Powercode integration"],
    dependencies=[Depends(customer_operator)],
)


from app.customers import powercode_native_api as native_api


@router.get('/native')
def native_dashboard(response: Response, db=Depends(get_db), u=Depends(require_admin)):
    response.headers['Cache-Control'] = 'no-store'
    return native_api.state(db)


@router.get('/native/privacy')
def native_privacy(response: Response,db=Depends(get_db),u=Depends(require_admin)):
    response.headers['Cache-Control']='no-store'
    return native_api.privacy(db)


@router.post('/native/privacy/backfill')
def native_backfill(body:native_api.Backfill,db=Depends(get_db),u=Depends(require_admin)):
    return run(db,u,lambda:native_api.backfill(db,u,body))


@router.post('/native/configuration')
def native_configuration(body: native_api.NativeConfiguration, db=Depends(get_db), u=Depends(require_admin)):
    return run(db, u, lambda: native_api.configure(db, u, body))


@router.post('/native/review')
def native_review(body: native_api.Review, db=Depends(get_db), u=Depends(require_admin)):
    return run(db, u, lambda: native_api.review(db, u, body))


@router.post('/native/disable')
def native_disable(db=Depends(get_db), u=Depends(require_admin)):
    from app.customers.powercode_models import PowercodeConnection
    def apply():
        c = db.scalar(select(PowercodeConnection).where(PowercodeConnection.id==1).with_for_update().execution_options(populate_existing=True))
        if c:
            c.emergency_disabled = True
            c.revision += 1
        s.audit(db, u, 'native_emergency_disabled')
        return {'disabled': True}
    return run(db, u, apply)


@router.get('/native/observations/{kind}')
def native_observations(kind: str, response: Response, offset: int=Query(0,ge=0,le=100000), db=Depends(get_db), u=Depends(require_admin)):
    response.headers['Cache-Control'] = 'no-store'
    return run(db, u, lambda: native_api.observations(db, kind, offset))


def native_operation(db, u, operation, customer_id=None):
    from app.customers.powercode_models import PowercodeConnection
    from app.customers.powercode_native import synchronize, synchronize_tickets, synchronize_equipment
    from app.customers.powercode_projection import minimize
    from app.integrations.read_only import IntegrationFailure
    from datetime import datetime, timezone, timedelta
    client = None
    try:
        s.lock(db)
        from sqlalchemy import text
        if not db.scalar(text('SELECT pg_try_advisory_xact_lock(950001)')):
            raise ValueError('Canonical customer reconciliation in progress')
        with native_api.reader(db,u) as client:
            if operation == 'synchronize':
                result = synchronize(db, u, client)
            elif operation == 'tickets':
                result = synchronize_tickets(db, u, client)
            elif operation == 'customer_equipment':
                result = synchronize_equipment(db, u, client, customer_id)
            else:
                minimize('/uapi/network/sites', client.payload('/uapi/network/sites'))
                result = {'read_only_connection': 'accepted', 'inventory_not_synchronized': True}
        c = db.get(PowercodeConnection, 1)
        # Linearize the final authority check with configuration/key revocation.
        # Network I/O has finished; the row lock is held only through commit.
        from sqlalchemy import select
        db.execute(select(PowercodeConnection).where(PowercodeConnection.id==1).with_for_update()).scalar_one()
        if client.authorization_check is not None:
            client.authorization_check()
        c.native_state = {**(c.native_state or {}), 'last_connection_success': datetime.now(timezone.utc).isoformat(), 'last_error':None,
            'operation_failures':{key:value for key,value in (c.native_state or {}).get('operation_failures',{}).items() if key!=operation},
            'next_attempt': (datetime.now(timezone.utc)+timedelta(seconds=60)).isoformat(), 'consecutive_failures':0,
            'endpoints':{**(c.native_state or {}).get('endpoints',{}),**client.endpoint_status}}
        s.audit(db, u, 'native_'+operation)
        db.commit()
        return {'succeeded': True, 'result': result}
    except IntegrationFailure as error:
        db.rollback()
        c = db.get(PowercodeConnection, 1)
        if c:
            previous_count=(c.native_state or {}).get('consecutive_failures',0)
            previous_count=previous_count if type(previous_count) is int else 0
            failures=dict((c.native_state or {}).get('operation_failures',{}))
            old=failures.get(operation,{})
            count=old.get('count',0)
            count=min(1000000,(count if type(count) is int else 0)+1)
            failures[operation]={'count':count,'error':error.code,'review_required':count>=5 or error.code in {
                'configuration_invalid','provider_application_failed','invalid_response','response_too_large','unsupported','limit_exceeded','pagination_invalid'}}
            c.native_state = {**(c.native_state or {}), 'last_failure': datetime.now(timezone.utc).isoformat(), 'last_error': error.code, 'last_failure_error':error.code,
                'operation_failures':failures,
                'consecutive_failures':min(1000000,previous_count+1),'last_failure_operation':operation,
                'endpoints': {**(c.native_state or {}).get('endpoints',{}),**(client.endpoint_status if client is not None else {})},
                'next_attempt': (datetime.now(timezone.utc)+timedelta(seconds=300 if error.code=='authentication_failed' else 60)).isoformat()}
            if c.source_key and operation=='synchronize':
                state=db.get(CustomerSyncState,'powercode-native')
                if state is None:
                    state=CustomerSyncState(provider='powercode-native');db.add(state)
                state.status,state.last_error,state.last_attempt_at='error',error.code,datetime.now(timezone.utc)
            s.audit(db,u,'native_failed')
            db.commit()
        return {'succeeded': False, 'error': error.code, 'previous_snapshot_preserved': True}
    except (ValueError, OSError):
        db.rollback()
        from fastapi import HTTPException
        raise HTTPException(409, 'Native preflight failed; verify approved profile, private key custody and completed private-field backfill') from None
    except SQLAlchemyError:
        db.rollback()
        from fastapi import HTTPException
        raise HTTPException(503, 'Native storage unavailable; the previous successful snapshot is retained') from None


@router.post('/native/test')
def native_test(db=Depends(get_db), u=Depends(require_admin)):
    return native_operation(db, u, 'test')


@router.post('/native/synchronize')
def native_synchronize(db=Depends(get_db), u=Depends(require_admin)):
    return native_operation(db, u, 'synchronize')


@router.post('/native/synchronize-tickets')
def native_synchronize_tickets(db=Depends(get_db), u=Depends(require_admin)):
    return native_operation(db, u, 'tickets')


@router.post('/native/customers/{customer_id}/equipment')
def native_customer_equipment(customer_id: int, db=Depends(get_db), u=Depends(require_admin)):
    return native_operation(db, u, 'customer_equipment', customer_id)


def run(db, user, fn):
    def call():
        try:
            return fn()
        except (ValueError, PermissionError) as exc:
            from fastapi import HTTPException

            raise HTTPException(
                403 if isinstance(exc, PermissionError) else 409, str(exc)
            ) from None

    return transaction(db, call)


@router.get("")
def dashboard(
    response: Response,
    offset: int = Query(0, ge=0, le=100000),
    db=Depends(get_db),
    u=Depends(financial_access),
):
    response.headers["Cache-Control"] = "no-store"

    def load():
        s.audit(db, u, "dashboard_viewed")
        packages = list(
            db.scalars(
                select(PowercodePackage)
                .order_by(PowercodePackage.external_id)
                .offset(offset)
                .limit(100)
            )
        )
        duplicate_contacts = (
            select(CustomerAccount.phone)
            .where(
                CustomerAccount.phone.is_not(None),
                CustomerAccount.source_deleted_at.is_(None),
            )
            .group_by(CustomerAccount.phone)
            .having(func.count() > 1)
        )
        groups = db.execute(
            select(
                CustomerService.status,
                CustomerService.service_type,
                CustomerService.currency,
                CustomerService.revenue_basis,
                func.count(),
                func.sum(CustomerService.monthly_recurring),
                CustomerService.package_id,
                CustomerService.site_id,
                func.count(CustomerService.monthly_recurring),
            )
            .where(CustomerService.source_deleted_at.is_(None))
            .group_by(
                CustomerService.status,
                CustomerService.service_type,
                CustomerService.currency,
                CustomerService.revenue_basis,
                CustomerService.package_id,
                CustomerService.site_id,
            )
        ).all()
        return {
            "configuration": s.config_view(db),
            "states": STATES,
            "offset": offset,
            "packages": [
                dict(s.package_view(p), digest=s.package_digest(p)) for p in packages
            ],
            "package_count": db.scalar(
                select(func.count()).select_from(PowercodePackage)
            ),
            "mappings": [
                view(m)
                for m in db.scalars(
                    select(PowercodePackageMapping)
                    .order_by(PowercodePackageMapping.plan_id)
                    .offset(offset)
                    .limit(100)
                )
            ],
            "provisions": [
                s.provision_view(p)
                for p in db.scalars(
                    select(PowercodeProvision)
                    .order_by(PowercodeProvision.id.desc())
                    .offset(offset)
                    .limit(100)
                )
            ],
            "provision_count": db.scalar(
                select(func.count()).select_from(PowercodeProvision)
            ),
            "synchronizations": [
                view(r)
                for r in db.scalars(
                    select(CustomerSyncRun)
                    .order_by(CustomerSyncRun.id.desc())
                    .offset(offset)
                    .limit(100)
                )
            ],
            "sync_state": view(db.get(CustomerSyncState, "powercode"))
            if db.get(CustomerSyncState, "powercode")
            else None,
            "customer_count": db.scalar(
                select(func.count()).select_from(CustomerAccount)
            ),
            "service_count": db.scalar(
                select(func.count()).select_from(CustomerService)
            ),
            "unmapped_services": db.scalar(
                select(func.count())
                .select_from(CustomerService)
                .where(
                    CustomerService.mapping_state != "verified",
                    CustomerService.source_deleted_at.is_(None),
                )
            ),
            "duplicate_contact_groups": db.scalar(
                select(func.count()).select_from(duplicate_contacts.subquery())
            ),
            "revenue_observations": [
                {
                    "status": r[0],
                    "technology": r[1],
                    "currency": r[2],
                    "basis": r[3],
                    "services": r[4],
                    "package_id": r[6],
                    "site_id": r[7],
                    "known_charge_services": r[8],
                    "missing_charge_services": r[4] - r[8],
                    "monthly_recurring": r[5] if r[0] == "active" else None,
                }
                for r in groups
            ],
            "financial_scope": "Source-reported contracted/estimated recurring charges only; not invoiced or collected revenue",
            "native_enabled": False,
            "provisioning_worker_registered": False,
        }

    return run(db, u, load)


@router.post("/configuration")
def configure(b: ConnectionInput, db=Depends(get_db), u=Depends(require_admin)):
    return run(db, u, lambda: s.configure(db, u, b))


@router.post("/credential")
def credential(b: CredentialInput, db=Depends(get_db), u=Depends(require_admin)):
    return run(db, u, lambda: s.credential(db, u, b))


@router.post("/package-mappings")
def mapping(b: MappingInput, db=Depends(get_db), u=Depends(require_admin)):
    return run(db, u, lambda: s.map_package(db, u, b))


@router.post("/provisions")
def prepare(
    b: ProvisionInput, response: Response, db=Depends(get_db), u=Depends(require_admin)
):
    response.headers["Cache-Control"] = "no-store"
    return run(db, u, lambda: s.prepare(db, u, b))


@router.get("/provisions/{ident}")
def preview(
    ident: int, response: Response, db=Depends(get_db), u=Depends(require_admin)
):
    response.headers["Cache-Control"] = "no-store"
    return run(db, u, lambda: s.preview(db, u, ident))


@router.post("/provisions/{ident}/decision/{action}")
def decision(
    ident: int,
    action: str,
    b: DecisionInput,
    db=Depends(get_db),
    u=Depends(require_admin),
):
    if action not in ("approve", "queue", "cancel"):
        from fastapi import HTTPException

        raise HTTPException(404, "Unsupported operation")
    return run(db, u, lambda: s.decide(db, u, ident, b, action))


@router.post("/provisions/{ident}/activation-authorization")
def activation(
    ident: int, b: ActivationInput, db=Depends(get_db), u=Depends(require_admin)
):
    return run(db, u, lambda: s.decide(db, u, ident, b, "approve_activation"))


@router.get("/provisions/{ident}/history")
def history(
    ident: int,
    offset: int = Query(0, ge=0, le=100000),
    db=Depends(get_db),
    u=Depends(require_admin),
):
    def load():
        if not db.get(PowercodeProvision, ident):
            raise LookupError()
        s.audit(db, u, "provision_history_viewed", ident)
        return {
            "events": [
                view(r)
                for r in db.scalars(
                    select(PowercodeProvisionEvent)
                    .where(PowercodeProvisionEvent.provision_id == ident)
                    .order_by(PowercodeProvisionEvent.id)
                    .offset(offset)
                    .limit(100)
                )
            ],
            "attempts": [
                view(r)
                for r in db.scalars(
                    select(PowercodeAttempt)
                    .where(PowercodeAttempt.provision_id == ident)
                    .order_by(PowercodeAttempt.id)
                    .offset(offset)
                    .limit(100)
                )
            ],
        }

    return run(db, u, load)


@router.get("/services/{ident}/status-history")
def service_history(
    ident: int,
    offset: int = Query(0, ge=0, le=100000),
    db=Depends(get_db),
    u=Depends(customer_operator),
):
    def load():
        if not db.get(CustomerService, ident):
            raise LookupError()
        s.audit(db, u, "service_history_viewed", ident)
        return [
            view(r)
            for r in db.scalars(
                select(PowercodeServiceHistory)
                .where(PowercodeServiceHistory.service_id == ident)
                .order_by(PowercodeServiceHistory.id)
                .offset(offset)
                .limit(100)
            )
        ]

    return run(db, u, load)
