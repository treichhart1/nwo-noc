"""A device restart resets alert evidence until it is confirmed again.

This is what the installed-browser VM check met seconds after a kernel reboot:
both routers answered at once with a lower uptime, so their alerts were
unconfirmed and Customer Health counted fewer services until three new samples.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.customer_health import service
from app.customers.models import CustomerAccount, CustomerService
from app.models.entities import Device, MonitoringAlert, Site, TelemetrySample
from app.services.monitoring_alerts import process
from app.services.monitoring_policy import ReliabilityPolicy
from test_rf_postgres_integration import postgres_db


def poll(db, device, at, uptime):
    db.add(TelemetrySample(device_id=device.id, sampled_at=at, raw_data={"mikrotik_v1": {
        "uptime_seconds": uptime, "temperature_c": None, "interfaces": [{"id": "*1", "running": False, "disabled": False}]}}))
    db.flush()
    process(db, device.id, now=at, policy=ReliabilityPolicy())
    db.flush()


@pytest.mark.parametrize("polled_first,expected", [(1, 1), (2, 0)])
def test_restarted_routers_leave_attention_until_reconfirmed(postgres_db, polled_first, expected):
    db, now = postgres_db, datetime.now(timezone.utc)
    site = Site(name="Restart evidence site")
    db.add(site)
    db.flush()
    routers = []
    for i in range(2):
        d = Device(source="synthetic", external_id=f"restart-{i}", name=f"Router {i}", enabled=True, authorized=True, wisp_site_id=site.id)
        account = CustomerAccount(external_id=f"restart-{i}", name="Synthetic", source_updated_at=now, last_synced_at=now - timedelta(seconds=600))
        db.add_all([d, account])
        db.flush()
        db.add(CustomerService(external_id=f"restart-{i}", customer_id=account.id, status="active", service_type="wireless", mapping_state="verified",
                               site_id=site.id, device_id=d.id, source_updated_at=now, last_synced_at=now - timedelta(seconds=600)))
        routers.append(d)
    db.flush()
    start = now - timedelta(seconds=480)
    count = lambda at: service.summary(db, at=at)["services_requiring_attention"]
    for n in range(3):
        for d in routers:
            poll(db, d, start + timedelta(seconds=60 * n), 86400 + 60 * n)
    assert count(start + timedelta(seconds=121)) == 2
    # Reboot. Contention used to delay one router, which kept its old alert.
    for d in routers[:polled_first]:
        poll(db, d, start + timedelta(seconds=180), 86400)
    assert count(start + timedelta(seconds=181)) == expected
    assert {a.state for a in db.scalars(select(MonitoringAlert).where(MonitoringAlert.device_id == routers[0].id))} == {"unknown"}
    for n in range(4, 7):
        for d in routers:
            poll(db, d, start + timedelta(seconds=60 * n), 86400 + 60 * (n - 3))
    assert count(start + timedelta(seconds=361)) == 2
    assert {a.episode for a in db.scalars(select(MonitoringAlert))} == {1}
