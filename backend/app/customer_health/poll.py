"""Bounded one-shot poller, isolated from the network monitoring worker."""
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from app.core.database import SessionLocal
from app.core.config import settings
from app.integrations.read_only import IntegrationFailure
from .models import HealthServer
from .service import poll,prune


def main():
    if not settings.libreqos_enabled or not settings.integrations_admin_approved or settings.offline_mode:
        return
    with SessionLocal() as db:
        ids=list(db.scalars(select(HealthServer.id).where(HealthServer.enabled.is_(True),HealthServer.approved.is_(True)).order_by(HealthServer.last_attempt_at.asc().nullsfirst(),HealthServer.id).limit(10)))
    for server_id in ids:
        with SessionLocal() as db:
            try:
                poll(db,server_id);db.commit()
            except IntegrationFailure:
                db.rollback()
        # Retention does not depend on a successful remote poll or its interval.
        for _ in range(settings.libreqos_retention_batches):
            with SessionLocal() as db:
                try:
                    deleted=prune(db);db.commit()
                    if not deleted:break
                except SQLAlchemyError:
                    db.rollback()
                    raise RuntimeError('Private customer health retention unavailable') from None


if __name__=='__main__':
    main()
