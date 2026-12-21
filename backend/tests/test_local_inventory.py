"""No provider transport; real canonical PostgreSQL transactions and consent."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import pytest
from sqlalchemy import select, func
from app.models.entities import User, AuditLog
from app.customers.models import CustomerAccount, CustomerService, CustomerSyncState
from app.customers.local_inventory import import_snapshot
from test_rf_postgres_integration import postgres_db


def fixture(db):
    now = datetime.now(timezone.utc)-timedelta(seconds=5)
    user = User(username='inventory-admin', email='inventory-admin@example.invalid', password_hash='synthetic-only-not-a-login', role='admin')
    other = CustomerAccount(external_id='unsubmitted-existing', source_updated_at=now, last_synced_at=now,
                            sms_opt_out=True, sms_consent='denied')
    db.add_all([user, other]); db.flush()
    service = CustomerService(external_id='unsubmitted-service', customer_id=other.id, status='active',
                              service_type='wireless', source_updated_at=now, last_synced_at=now)
    db.add(service); db.commit()
    raw = json.dumps({'schema_version':'noc-powercode-export-v1', 'snapshot_id':'operator-reviewed-1', 'cursor':'local-review-only',
                      'mode':'full', 'complete':True, 'as_of':now.isoformat(),
                      'accounts':[{'external_id':'import-account', 'updated_at':now.isoformat()}],
                      'services':[{'external_id':'import-service','account_id':'import-account','status':'active',
                                   'service_type':'wireless','updated_at':now.isoformat()}]}).encode()
    return raw, other.id, service.id


def test_dry_run_commit_omissions_consent_cursors_and_replay(postgres_db):
    db = postgres_db; raw, account, service = fixture(db)
    initial = db.scalar(select(func.count()).select_from(CustomerAccount))
    assert import_snapshot(db, raw, administrator='inventory-admin')['status'] == 'preview'
    assert db.scalar(select(func.count()).select_from(CustomerAccount)) == initial
    digest = hashlib.sha256(raw).hexdigest()
    assert import_snapshot(db, raw, administrator='inventory-admin', approved_sha256=digest)['status'] == 'committed'
    assert db.scalar(select(func.count()).select_from(CustomerAccount)) == initial + 1
    assert db.get(CustomerAccount, account).sms_opt_out and db.get(CustomerAccount, account).source_deleted_at is None
    assert db.get(CustomerService, service).status == 'active' and db.get(CustomerService, service).source_deleted_at is None
    state = db.get(CustomerSyncState, 'powercode')
    assert state.cursor is None and state.watermark is None and state.status == 'operator_snapshot'
    assert import_snapshot(db, raw, administrator='inventory-admin', approved_sha256=digest)['status'] == 'already_applied'
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action=='customer.operator_inventory')) == 1


@pytest.mark.parametrize('kind',['hash','actor','deleted','incomplete','stale','packages'])
def test_invalid_snapshot_never_mutates_canonical_data(postgres_db, kind):
    db = postgres_db; raw, account, service = fixture(db)
    data = json.loads(raw)
    if kind == 'deleted': data['accounts'][0]['deleted'] = True
    if kind == 'incomplete': data['complete'] = False
    if kind == 'stale':
        at=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()
        data['as_of']=at;data['accounts'][0]['updated_at']=at;data['services'][0]['updated_at']=at
    if kind == 'packages': data['packages']=[{}]
    raw=json.dumps(data).encode()
    before=db.scalar(select(func.count()).select_from(CustomerAccount))
    with pytest.raises((ValueError,PermissionError,RuntimeError)):
        import_snapshot(db, raw, administrator='not-admin' if kind=='actor' else 'inventory-admin',
                        approved_sha256='0'*64 if kind=='hash' else hashlib.sha256(raw).hexdigest())
    db.rollback()
    assert db.scalar(select(func.count()).select_from(CustomerAccount)) == before
    assert db.get(CustomerAccount,account).sms_opt_out and db.get(CustomerService,service).status=='active'


def test_monitoring_upsert_preserves_omitted_contacts_finance_and_approved_mapping(postgres_db):
    from decimal import Decimal
    db=postgres_db; raw, account, service=fixture(db)
    a=db.get(CustomerAccount,account);s=db.get(CustomerService,service)
    a.phone='+15555550123';a.email='synthetic-private@example.invalid'
    s.monthly_recurring=Decimal('79.00');s.currency='USD';s.revenue_basis='contracted';s.package_id='existing-package'
    s.source_refs={'tower':'existing-reviewed-tower'};s.mapping_state='verified'
    db.commit()
    value=json.loads(raw)
    value['accounts'][0]['external_id']=a.external_id
    value['services'][0].update(external_id=s.external_id,account_id=a.external_id)
    raw=json.dumps(value).encode()
    result=import_snapshot(db,raw,administrator='inventory-admin',approved_sha256=hashlib.sha256(raw).hexdigest())
    assert result['status']=='committed'
    db.refresh(a);db.refresh(s)
    assert a.phone=='+15555550123' and a.email=='synthetic-private@example.invalid' and a.sms_opt_out
    assert s.monthly_recurring==Decimal('79.00') and s.currency=='USD' and s.revenue_basis=='contracted'
    assert s.package_id=='existing-package' and s.source_refs=={'tower':'existing-reviewed-tower'} and s.mapping_state=='verified'
