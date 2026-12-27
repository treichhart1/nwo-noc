import pytest
from app.customers.powercode_snapshot import ticket_pages, local_watermark
from app.integrations.read_only import IntegrationFailure


class Pages:
    def __init__(self, total=201, mutate=None):
        self.total, self.calls, self.mutate = total, [], mutate
    def payload(self, path, params):
        self.calls.append(params)
        page = params['_page']
        data = {'tickets': [{'TicketID': n} for n in range((page-1)*100+1, min(page*100, self.total)+1)],
            'page': page, 'pageSize': 100, 'totalCount': self.total}
        return self.mutate(data) if self.mutate else data


def test_stable_bounded_pagination_and_local_cursor():
    reader = Pages()
    rows = ticket_pages(reader, updated_since='2026-12-26 10:00:00', server_timezone='America/New_York')
    assert len(rows) == 201 and len(reader.calls) == 6
    assert all(p['_orderBy'] == 'TicketID ASC' for p in reader.calls)
    assert reader.calls[0]['updatedSince'] == '2026-12-26 10:00:00'


@pytest.mark.parametrize('value', ['2026-11-01 01:30:00', '2026-03-08 02:30:00', '2026-12-26T10:00:00Z'])
def test_ambiguous_nonexistent_and_timezone_suffixed_cursor_rejected(value):
    with pytest.raises(IntegrationFailure):
        local_watermark(value, 'America/New_York')


@pytest.mark.parametrize('change', [
    lambda d: {**d, 'page': 2}, lambda d: {**d, 'pageSize': 101},
    lambda d: {**d, 'totalCount': True}, lambda d: {**d, 'tickets': d['tickets'][:-1]},
    lambda d: {**d, 'tickets': [{'TicketID': 1}] * 100},
])
def test_inconsistent_and_duplicate_pages_fail_closed(change):
    with pytest.raises(IntegrationFailure):
        ticket_pages(Pages(mutate=change))


def test_page_budget_does_not_return_partial_success():
    reader = Pages(total=201)
    with pytest.raises(IntegrationFailure):
        ticket_pages(reader, max_pages=2)
    assert len(reader.calls) == 1


def test_changed_total_cannot_be_committed_as_complete_snapshot():
    def change(data):
        return {**data, 'totalCount': 200} if data['page'] == 2 else data
    with pytest.raises(IntegrationFailure):
        ticket_pages(Pages(mutate=change))


def test_empty_ticket_inventory_is_valid_but_requires_page_metadata():
    assert ticket_pages(Pages(total=0)) == []


def test_equal_counts_with_changed_ticket_content_are_not_a_stable_snapshot():
    class Changing(Pages):
        def payload(self,*args,**kwargs):
            data=super().payload(*args,**kwargs)
            if len(self.calls)>3:
                data['tickets'][0]['Summary']='Changed between bounded passes'
            return data
    with pytest.raises(IntegrationFailure,match='pagination_invalid'):
        ticket_pages(Changing())


def test_cursor_uses_provider_activity_and_never_advances_from_local_time():
    from datetime import datetime,timezone
    from app.customers.powercode_snapshot import advance_ticket_cursor
    at=datetime(2026,12,26,12,tzinfo=timezone.utc)
    assert advance_ticket_cursor([{'LastActivity':'2026-12-26 11:30:00'}],'UTC',None,at)==('2026-12-26 11:28:00','provider_activity_with_overlap')
    assert advance_ticket_cursor([{'LastActivity':None}],'UTC',None,at)==(None,'provider_timestamp_review_required')
    assert advance_ticket_cursor([{'LastActivity':'2026-12-27 11:30:00'}],'UTC',None,at)==(None,'provider_clock_review_required')
    assert advance_ticket_cursor([],'UTC','2026-12-26 11:28:00',at)==('2026-12-26 11:28:00','unchanged_no_updates')


def test_operation_failure_hold_does_not_disable_independent_inventory(monkeypatch):
    from types import SimpleNamespace
    from app.core.config import settings
    from app.customers.powercode_poll import cycle
    from app.customers import powercode_routes
    from app.customers.powercode_models import PowercodeConnection
    monkeypatch.setattr(settings,'powercode_native_enabled',True)
    monkeypatch.setattr(settings,'offline_mode',False)
    monkeypatch.setattr(settings,'integrations_admin_approved',True)
    connection=SimpleNamespace(emergency_disabled=False,updated_by=1,native_options={},native_state={
        'last_error':'pagination_invalid','operation_failures':{'tickets':{'review_required':True}}})
    actor=SimpleNamespace(role='admin',is_active=True)
    class Database:
        def get(self,model,identity):return connection if model is PowercodeConnection else actor
    calls=[]
    monkeypatch.setattr(powercode_routes,'native_operation',lambda db,user,operation: calls.append(operation) or {'succeeded':True})
    assert cycle(Database())=={'succeeded':True}
    assert calls==['synchronize']
