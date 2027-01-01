"""Bounded minimized read snapshots. No raw response persistence or CRM writes."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.integrations.read_only import IntegrationFailure
from app.customers.powercode_projection import minimize, source_id, reconcile_rows, compare_id_sets, equipment_review

TICKETS = '/uapi/tickets/tickets'


def local_watermark(value, timezone):
    """Reject gaps/ambiguous DST; never guess a server-local incremental cursor."""
    try:
        zone = ZoneInfo(timezone)
        naive = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        first, second = (naive.replace(tzinfo=zone, fold=f) for f in (0, 1))
        if first.utcoffset() != second.utcoffset():
            raise ValueError()
        if first.astimezone(ZoneInfo('UTC')).astimezone(zone).replace(tzinfo=None) != naive:
            raise ValueError()
        return value
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        raise IntegrationFailure('configuration_invalid') from None


def advance_ticket_cursor(rows, timezone, previous, at):
    """Advance only from observed provider activity, never the NOC wall clock."""
    from datetime import timedelta
    try:
        zone=ZoneInfo(timezone)
        stamps=[datetime.strptime(local_watermark(row.get('LastActivity'),timezone),'%Y-%m-%d %H:%M:%S').replace(tzinfo=zone)
            for row in rows]
        if not stamps:
            return previous,'unchanged_no_updates'
        latest=max(stamps)
        if latest>at.astimezone(zone)+timedelta(seconds=120):
            return previous,'provider_clock_review_required'
        candidate=local_watermark((latest-timedelta(seconds=120)).strftime('%Y-%m-%d %H:%M:%S'),timezone)
        if previous and candidate<local_watermark(previous,timezone):
            return previous,'unchanged_previous_cursor'
        return candidate,'provider_activity_with_overlap'
    except (IntegrationFailure,ValueError,TypeError,KeyError):
        return previous,'provider_timestamp_review_required'


def _ticket_pass(reader, *, max_pages=10, updated_since=None, server_timezone=None):
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 40:
        raise IntegrationFailure('configuration_invalid')
    base = {'_pageSize': 100, '_orderBy': 'TicketID ASC'}
    if updated_since is not None:
        base['updatedSince'] = local_watermark(updated_since, server_timezone)
    rows, expected, previous = [], None, 0
    for page in range(1, max_pages + 1):
        data = minimize(TICKETS, reader.payload(TICKETS, params={**base, '_page': page}))
        if not isinstance(data, dict) or not isinstance(data.get('tickets'), list):
            raise IntegrationFailure('invalid_response')
        total = data.get('totalCount')
        if isinstance(total, bool) or not isinstance(total, int) or not 0 <= total <= max_pages * 100:
            raise IntegrationFailure('limit_exceeded')
        if any(type(data.get(k)) is not int for k in ('page', 'pageSize')) or data.get('page') != page or data.get('pageSize') != 100:
            raise IntegrationFailure('invalid_response')
        if expected is not None and expected != total:
            raise IntegrationFailure('invalid_response')
        expected = total
        batch = data['tickets']
        if len(batch) != min(100, total - len(rows)):
            raise IntegrationFailure('invalid_response')
        for row in batch:
            ident = int(source_id(row.get('TicketID')))
            if ident <= previous:
                raise IntegrationFailure('invalid_response')
            previous = ident
        rows.extend(batch)
        if len(rows) == total:
            return rows
    raise IntegrationFailure('limit_exceeded')


def ticket_pages(reader, *, max_pages=10, updated_since=None, server_timezone=None):
    import json
    options={'max_pages':max_pages,'updated_since':updated_since,'server_timezone':server_timezone}
    first=_ticket_pass(reader,**options)
    second=_ticket_pass(reader,**options)
    def stable(rows):
        # IdleTime is explicitly a changing age counter, not ticket content.
        return json.dumps([{k:v for k,v in row.items() if k!='IdleTime'} for row in rows],
            sort_keys=True,separators=(',',':'),allow_nan=False)
    if stable(first)!=stable(second):
        raise IntegrationFailure('pagination_invalid')
    return second


def inventory(reader):
    """One bounded candidate snapshot; caller must review and commit atomically.

    No equipment fan-out, missing-record tombstones or implicit canonical links.
    Stable ID comparisons expose incomplete/conflicting source relationships.
    """
    accounts = minimize('/uapi/customer/byStatus', reader.payload('/uapi/customer/byStatus', params={'status': 'Active'}))
    directory = minimize('/uapi/customer/customers', reader.payload('/uapi/customer/customers', params={'status': 'Active'}))
    equipment = minimize('/uapi/equipment/equipments', reader.payload('/uapi/equipment/equipments'))
    sites = minimize('/uapi/network/sites', reader.payload('/uapi/network/sites'))
    try:
        customers, devices, locations = directory['customers'], equipment['equipment'], sites['sites']
        if not all(isinstance(x, list) for x in (accounts, customers, devices, locations)):
            raise TypeError()
    except (KeyError, TypeError):
        raise IntegrationFailure('invalid_response') from None
    account_ids, directory_ids = reconcile_rows(accounts, 'CustomerID'), reconcile_rows(customers, 'id')
    return {'accounts': accounts, 'directory': customers, 'equipment': devices, 'sites': locations,
        'account_reconciliation': account_ids, 'directory_reconciliation': directory_ids,
        'id_comparison': compare_id_sets(account_ids, directory_ids),
        'topology_review': equipment_review(devices, locations), 'complete_authoritative_inventory': False}
