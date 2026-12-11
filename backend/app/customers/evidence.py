"""Canonical freshness and confirmed impact predicates shared by private readers."""
from datetime import timedelta, timezone
from sqlalchemy import and_
from .models import IncidentCustomer


def source_times_current(account_at, service_at, at, max_age):
    def current(value):
        if value is None:return False
        if value.tzinfo is None:value=value.replace(tzinfo=timezone.utc)
        return 0 <= (at-value).total_seconds() <= max_age
    return current(account_at) and current(service_at)


def confirmed_impact(service_id, at):
    # A recorded association is not necessarily an affected customer: alternate
    # paths and unknown/probable dependency analyses must not become confirmed.
    return and_(IncidentCustomer.service_id==service_id,
                IncidentCustomer.classification=='confirmed',
                IncidentCustomer.evaluated_at>=at-timedelta(minutes=15),
                IncidentCustomer.evaluated_at<=at)
