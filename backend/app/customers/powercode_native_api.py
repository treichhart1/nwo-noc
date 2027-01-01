"""Private installed-profile configuration; no billing/provisioning operations."""
from typing import Literal
from uuid import uuid4
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pydantic import Field, field_validator
from sqlalchemy import select, func, update
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.host_scope import signed_source
from app.customers.powercode_contracts import SafeModel, validate_origin
from app.customers.powercode_models import PowercodeConnection, PowercodeObservation
from app.customers.powercode_read import PROFILE, PowercodeReader, private_address
from app.customers.powercode_native import private_store_ready
from app.customers import powercode_service as shared
from app.notifications.models import NotificationCredential
from app.notifications.secrets import unseal
from app.integrations.read_only import ReadPolicy, POWERCODE_READ_PATHS, IntegrationFailure, origin
from app.signup import crypto
from app.customers.powercode_evidence import read as read_observation


class Backfill(SafeModel):
    limit: int = Field(1000, ge=1, le=1000, strict=True)


def privacy(db):
    from app.customers import private_fields
    try:
        private_fields.key()
        crypto.master()
        from app.notifications.sms_identity import contact_hash
        contact_hash('+15555550123')
        remaining=private_fields.remaining_plaintext(db)
        return {'encryption_enabled':private_fields.enabled(),'keys_available':True,
            'remaining_legacy_records':remaining,'ready':private_fields.enabled() and remaining==0,
            'offline_maintenance':settings.offline_mode}
    except (ValueError,OSError):
        return {'encryption_enabled':private_fields.enabled(),'keys_available':False,
            'remaining_legacy_records':None,'ready':False,'offline_maintenance':settings.offline_mode}


def backfill(db,user,body):
    from app.customers import private_fields
    from sqlalchemy import text
    shared.admin(user)
    shared.lock(db)
    if not db.scalar(text('SELECT pg_try_advisory_xact_lock(950001)')):
        raise ValueError('Customer reconciliation in progress')
    if settings.notifications_worker_enabled or settings.sms_native_worker_enabled or settings.email_native_worker_enabled:
        raise ValueError('Quiesce communication workers before offline private-store maintenance')
    changed=private_fields.backfill(db,limit=body.limit)
    shared.audit(db,user,'native_private_store_backfilled')
    return {'changed':changed,**privacy(db)}


class NativeConfiguration(SafeModel):
    expected_revision: int = Field(ge=0)
    endpoint: str = Field(max_length=500)
    address: str = Field(max_length=64)
    emergency_disabled: bool = Field(True, strict=True)
    server_timezone: str = Field(max_length=64)
    configured_unit: Literal['unreviewed', 'kbps'] = 'unreviewed'
    maxin_direction: Literal['unreviewed', 'download'] = 'unreviewed'
    advertised_unit: Literal['unreviewed', 'kbps', 'mbps'] = 'unreviewed'
    full_interval_seconds: int = Field(1800, ge=900, le=86400, strict=True)
    ticket_interval_seconds: int = Field(300, ge=300, le=3600, strict=True)
    reviewed_billing_status: dict[str, Literal['active', 'suspended', 'disconnected', 'unknown']] = Field(default_factory=dict, max_length=20)

    @field_validator('endpoint')
    @classmethod
    def endpoint_value(cls, value):
        return validate_origin(value)

    @field_validator('server_timezone')
    @classmethod
    def timezone_value(cls, value):
        try:
            ZoneInfo(value)
        except (ValueError, KeyError):
            raise ValueError('Reviewed IANA server timezone required') from None
        return value


    @field_validator('reviewed_billing_status')
    @classmethod
    def bounded_status(cls, value):
        if any(not key or len(key)>60 for key in value):
            raise ValueError('Bounded reviewed billing statuses required')
        return value


class Review(SafeModel):
    kind: Literal['customer', 'assignment', 'equipment', 'site', 'ticket']
    external_id: str = Field(pattern=r'^[0-9]{1,18}$')
    digest: str = Field(pattern=r'^[a-f0-9]{64}$')
    customer_id: int | None = Field(None, gt=0)
    service_id: int | None = Field(None, gt=0)
    device_id: int | None = Field(None, gt=0)
    site_id: int | None = Field(None, gt=0)
    ticket_key: str | None = Field(None, max_length=120)
    reviewed_category: Literal['performance_complaint','reliability','billing','other'] | None = None


def review(db, user, body):
    from app.customers.models import CustomerAccount, CustomerService
    from app.models.entities import Device, Site
    from app.customer_support.models import Ticket
    shared.admin(user)
    shared.lock(db)
    connection = db.get(PowercodeConnection, 1)
    row = db.get(PowercodeObservation, (connection.source_key, body.kind, body.external_id)) if connection else None
    if row is None or row.digest != body.digest:
        raise ValueError('Evidence changed; refresh and review again')
    read_observation(row)  # Verify ciphertext/source binding, not merely a stored marker.
    if row.review_state in {'not_observed_latest_snapshot','configuration_changed_review_required',
        'conflicting_source_records','missing_directory_record','account_status_review_required'}:
        raise ValueError('Fresh authoritative synchronization required before approving this source evidence')
    if body.kind=='assignment' and row.review_state in {'non_internet_billing_item','unverified_service_kind'}:
        raise ValueError('Verified internet assignment required before binding an internet service')
    if body.reviewed_category is not None and body.kind!='ticket':
        raise ValueError('Only ticket evidence may receive a reviewed support classification')
    if body.kind == 'customer':
        if body.customer_id is None or any((body.service_id, body.device_id, body.site_id, body.ticket_key)):
            raise ValueError('A customer review requires only a canonical customer')
        if db.get(CustomerAccount, body.customer_id) is None:
            raise ValueError('Canonical customer unavailable')
        if row.customer_id is not None and row.customer_id!=body.customer_id:
            raise ValueError('Existing customer associations require a reviewed reassociation migration; current records retained')
        other = db.scalar(select(PowercodeObservation.external_id).where(PowercodeObservation.source_key==connection.source_key,
            PowercodeObservation.kind=='customer', PowercodeObservation.customer_id==body.customer_id,
            PowercodeObservation.external_id!=body.external_id).limit(1))
        if other:
            raise ValueError('Canonical customer already associated with another source account; review the conflict')
        row.customer_id = body.customer_id
    elif body.kind in {'assignment', 'equipment', 'site'}:
        if body.customer_id is not None or body.ticket_key is not None or not (body.service_id or body.device_id or body.site_id):
            raise ValueError('Infrastructure review requires an explicit device or site only')
        if body.service_id:
            if body.kind!='assignment':
                raise ValueError('Only a service assignment can bind a canonical service')
            service = db.get(CustomerService, body.service_id)
            if service is None or service.customer_id!=row.customer_id:
                raise ValueError('Canonical service customer must match reviewed source customer')
            duplicate = db.scalar(select(PowercodeObservation.external_id).where(PowercodeObservation.source_key==connection.source_key,
                PowercodeObservation.kind=='assignment', PowercodeObservation.service_id==body.service_id,
                PowercodeObservation.external_id!=body.external_id).limit(1))
            if duplicate:
                raise ValueError('Canonical service already bound to another assignment')
            row.service_id = body.service_id
        device = db.get(Device, body.device_id) if body.device_id else None
        site = db.get(Site, body.site_id) if body.site_id else None
        if body.device_id and device is None or body.site_id and site is None:
            raise ValueError('Canonical infrastructure unavailable')
        if device and site and device.wisp_site_id != site.id:
            raise ValueError('Conflicting canonical device and site associations')
        row.device_id, row.site_id = body.device_id, body.site_id
        if body.kind=='assignment':
            service = db.get(CustomerService, row.service_id) if row.service_id else None
            if service is None:
                raise ValueError('Canonical internet service association required')
            if body.device_id or body.site_id:
                service.device_id, service.site_id = body.device_id, body.site_id or (device.wisp_site_id if device else None)
                service.mapping_state = 'verified'
    else:
        if (not body.ticket_key and body.reviewed_category is None) or any((body.customer_id, body.service_id, body.device_id, body.site_id)):
            raise ValueError('Ticket review requires a classification or existing local ticket')
        if body.ticket_key:
            ticket = db.get(Ticket, body.ticket_key)
            if ticket is None or row.customer_id is None or ticket.customer_id != row.customer_id:
                raise ValueError('Ticket customer association must match reviewed source evidence')
            row.ticket_key = ticket.submission_key
        if body.reviewed_category is not None:
            if row.customer_id is None:
                raise ValueError('Reviewed canonical customer association required before support classification')
            row.classification = body.reviewed_category
    row.review_state = 'administrator_reviewed'
    row.reviewed_by, row.reviewed_at = user.id, datetime.now(timezone.utc)
    shared.audit(db, user, 'native_association_reviewed', f'{connection.source_key}:{body.kind}:{body.external_id}')
    return {'reviewed': True, 'external_changes': False}



def state(db):
    connection = db.get(PowercodeConnection, 1)
    configured = connection is not None and connection.auth_method == 'powercode_v2_key_only'
    return {'profile': PROFILE, 'contract_sha256': '032243f42be441c9dcc97517694c743c4cd2c30776175550b4ee9c9e6d5d3d68',
        'revision': connection.revision if connection else 0, 'source_key': connection.source_key if configured else None,
        'endpoint': connection.endpoint if configured else None, 'options': connection.native_options if configured else {},
        'emergency_disabled': connection.emergency_disabled if configured else True,
        'host_enabled': settings.powercode_native_enabled or signed_source('powercode'), 'offline_mode': settings.offline_mode,
        'credential_configured': db.get(NotificationCredential, 'powercode') is not None,
        'state': connection.native_state if configured else {}, 'writes_supported': False,
        'paths': sorted(POWERCODE_READ_PATHS), 'evidence': 'offline software acceptance; live connectivity not verified'}


def configure(db, user, body):
    shared.admin(user)
    shared.lock(db)  # Keep lock order consistent before changing interpretation state.
    connection = db.scalar(select(PowercodeConnection).where(PowercodeConnection.id==1).with_for_update().execution_options(populate_existing=True))
    if (connection.revision if connection else 0) != body.expected_revision:
        raise ValueError('Configuration changed; refresh')
    if not body.emergency_disabled:
        private_store_ready(db)
        direct = settings.powercode_native_enabled and not settings.offline_mode and settings.integrations_admin_approved
        if not direct and not signed_source('powercode', body.endpoint, body.address):
            raise ValueError('Separately authorized host read-only activation required')
    address = private_address(body.address, [body.address])
    # Origin/IP changes never silently reuse reviewed source associations.
    if connection and connection.source_key and (connection.endpoint != body.endpoint or (connection.native_options or {}).get('address') != address):
        raise ValueError('Source identity change requires reviewed new-source migration; existing associations retained')
    if connection is None:
        connection = PowercodeConnection(id=1, updated_by=user.id)
        db.add(connection)
    old_options=connection.native_options or {}
    new_options=body.model_dump(exclude={'endpoint','expected_revision','emergency_disabled'})
    interpretation_changed=any(old_options.get(key)!=new_options.get(key) for key in (
        'configured_unit','maxin_direction','advertised_unit','reviewed_billing_status','server_timezone'))
    zone_changed=old_options.get('server_timezone')!=new_options.get('server_timezone')
    connection.source_key = connection.source_key or str(uuid4())
    connection.endpoint = connection.allowed_origin = body.endpoint
    connection.auth_method = 'powercode_v2_key_only'
    connection.emergency_disabled = body.emergency_disabled
    connection.native_options = new_options
    connection.native_state = {**(connection.native_state or {}),'last_error':None,'next_attempt':None,'consecutive_failures':0,'operation_failures':{}}
    if interpretation_changed:
        db.execute(update(PowercodeObservation).where(PowercodeObservation.source_key==connection.source_key,
            PowercodeObservation.kind.in_(['customer','assignment'])).values(review_state='configuration_changed_review_required'))
        connection.native_state={**connection.native_state,'inventory_refresh_required':True}
    if zone_changed:
        connection.native_state={**connection.native_state,'ticket_cursor':None,'ticket_last_success':None,
            'ticket_cursor_status':'server_timezone_changed_full_read_required'}
    connection.revision = (connection.revision or 0) + 1
    connection.updated_at, connection.updated_by = datetime.now(timezone.utc), user.id
    db.flush()
    shared.audit(db, user, 'native_configuration_reviewed')
    return state(db)


def reader(db,actor=None):
    connection = db.get(PowercodeConnection, 1)
    if not settings.powercode_native_enabled or settings.offline_mode or not settings.integrations_admin_approved:
        raise IntegrationFailure('disabled')
    if connection is None or connection.emergency_disabled or connection.auth_method != 'powercode_v2_key_only':
        raise IntegrationFailure('disabled')
    private_store_ready(db)
    if (connection.native_state or {}).get('last_error') == 'authentication_failed':
        raise IntegrationFailure('authentication_failed')
    retry_at = (connection.native_state or {}).get('next_attempt')
    if retry_at:
        try:
            if datetime.fromisoformat(retry_at) > datetime.now(timezone.utc):
                raise IntegrationFailure('rate_limited')
        except (ValueError, TypeError):
            raise IntegrationFailure('configuration_invalid') from None
    revision = connection.revision
    requester_id=actor.id if actor is not None else connection.updated_by
    credential = db.get(NotificationCredential, 'powercode')
    if credential is None:
        raise IntegrationFailure('configuration_invalid')
    token = unseal(settings.notifications_vault_key_file, credential.ciphertext)
    ciphertext = credential.ciphertext
    def authorized():
        # Separate short read observes revocation even while the caller owns a
        # snapshot transaction. No secrets or network response data are logged.
        with Session(db.get_bind()) as check:
            from app.models.entities import User
            fresh = check.get(PowercodeConnection, 1)
            secret = check.get(NotificationCredential, 'powercode')
            if fresh is None or fresh.revision != revision or fresh.emergency_disabled or secret is None or secret.ciphertext != ciphertext:
                raise IntegrationFailure('disabled')
            for ident in {requester_id,fresh.updated_by}:
                user=check.get(User,ident)
                if user is None or not user.is_active or user.role!='admin':
                    raise IntegrationFailure('disabled')
    allowed = tuple(x.strip() for x in settings.powercode_allowed_origins.split(',') if x.strip())
    addresses = tuple(x.strip() for x in settings.powercode_allowed_addresses.split(',') if x.strip())
    policy = ReadPolicy(origin(connection.endpoint), allowed, POWERCODE_READ_PATHS, True, True)
    return PowercodeReader(policy, token, address=connection.native_options.get('address'), approved_addresses=addresses,
        authorization_check=authorized, max_requests=32)


def observations(db, kind, offset=0):
    allowed = {'customer', 'directory', 'assignment', 'package', 'equipment', 'site', 'ticket', 'customer_equipment'}
    if kind not in allowed:
        raise ValueError('Unsupported evidence kind')
    connection = db.get(PowercodeConnection, 1)
    if connection is None or not connection.source_key:
        return {'rows': [], 'total': 0}
    statement = select(PowercodeObservation).where(PowercodeObservation.source_key==connection.source_key, PowercodeObservation.kind==kind)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    rows = db.scalars(statement.order_by(PowercodeObservation.external_id).offset(offset).limit(50))
    return {'total': total, 'offset': offset, 'rows': [{'external_id': row.external_id, 'digest': row.digest,
        'review_state': row.review_state, 'observed_at': row.observed_at, 'customer_id': row.customer_id,
        'classification':row.classification,'reviewed_at':row.reviewed_at,'evidence_kind':row.evidence_kind,
        'service_id': row.service_id, 'device_id': row.device_id, 'site_id': row.site_id,
        'data': read_observation(row)} for row in rows]}
