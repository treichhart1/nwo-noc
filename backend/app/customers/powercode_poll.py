"""Optional bounded one-shot native poller; independent of monitoring workers."""
from datetime import datetime, timezone
from sqlalchemy import select, create_engine, and_
from sqlalchemy.orm import Session, aliased
from app.core.config import settings
from app.core.database import connection_options
from app.customers.powercode_models import PowercodeConnection, PowercodeObservation
from app.models.entities import User


def due(state, field, seconds, at):
    value = state.get(field)
    if value is None:
        return True
    try:
        stamp = datetime.fromisoformat(value)
        return stamp.tzinfo is not None and (at-stamp).total_seconds() >= seconds
    except (ValueError, TypeError):
        return False  # Corrupt scheduling state requires review, never a tight loop.


def cycle(db, *, operations=None):
    from app.customers.powercode_routes import native_operation
    if not settings.powercode_native_enabled or settings.offline_mode or not settings.integrations_admin_approved:
        return {'status': 'disabled'}
    connection = db.get(PowercodeConnection, 1)
    if connection is None or connection.emergency_disabled:
        return {'status': 'disabled'}
    state = connection.native_state or {}
    if state.get('last_error') == 'authentication_failed':
        return {'status': 'credential_rotation_required'}
    failures=state.get('operation_failures',{})
    def permitted(operation):
        # A signed host scope may allow fewer reads than the saved connection.
        if operations is not None and operation not in operations:
            return False
        return not failures.get(operation,{}).get('review_required',False)
    at = datetime.now(timezone.utc)
    if state.get('next_attempt'):
        try:
            if datetime.fromisoformat(state['next_attempt']) > at:
                return {'status': 'backoff'}
        except (ValueError, TypeError):
            return {'status': 'scheduling_review_required'}
    actor = db.get(User, connection.updated_by)
    if not actor or actor.role!='admin' or not actor.is_active:
        return {'status': 'administrator_review_required'}
    options=connection.native_options or {}
    full,tickets=options.get('full_interval_seconds',1800),options.get('ticket_interval_seconds',300)
    if type(full) is not int or not 900<=full<=86400 or type(tickets) is not int or not 300<=tickets<=3600:
        return {'status':'scheduling_review_required'}
    if permitted('synchronize') and (state.get('inventory_refresh_required') is True or due(state, 'last_success', full, at)):
        return native_operation(db, actor, 'synchronize')
    if permitted('tickets') and due(state, 'ticket_last_success', tickets, at):
        return native_operation(db, actor, 'tickets')
    cached = aliased(PowercodeObservation)
    identity = db.scalar(select(PowercodeObservation.external_id).outerjoin(cached, and_(
        cached.source_key==PowercodeObservation.source_key, cached.kind=='customer_equipment',
        cached.external_id==PowercodeObservation.external_id)).where(PowercodeObservation.source_key==connection.source_key,
        PowercodeObservation.kind=='customer', PowercodeObservation.customer_id.is_not(None)).order_by(
        cached.observed_at.asc().nullsfirst(), PowercodeObservation.external_id).limit(1))
    if identity and permitted('customer_equipment'):
        return native_operation(db, actor, 'customer_equipment', identity)
    if any(value.get('review_required') for value in failures.values()):
        return {'status':'contract_or_snapshot_review_required'}
    return {'status': 'no_reviewed_customer_mappings'}


def main():
    if not settings.powercode_native_enabled or settings.offline_mode or not settings.integrations_admin_approved:
        return
    engine = create_engine(settings.database_url, pool_size=1, max_overflow=1, pool_pre_ping=True,
        hide_parameters=True, **connection_options)
    try:
        with Session(engine) as db:
            cycle(db)
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
