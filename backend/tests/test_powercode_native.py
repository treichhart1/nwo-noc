"""Disposable PostgreSQL native evidence, not live compatibility certification."""
from uuid import uuid4
from copy import deepcopy
import pytest
from sqlalchemy import select, text, func
from sqlalchemy.orm import Session
from cryptography.fernet import Fernet
from app.core.config import settings
from app.customers import powercode_native as native
from app.customers.models import CustomerAccount, CustomerService
from app.customers.powercode_models import PowercodeConnection, PowercodeObservation
from app.customer_support.models import Ticket
from app.models.entities import User
from app.signup import crypto
from tests.test_support_conversations import pg_database
from tests.powercode_native_fixtures import inventory, CANARY


def test_source_evidence_swap_invalidates_health_instead_of_trusting_cached_limits(store):
    from app.customers.powercode_evidence import read
    from app.customers.powercode_health import profile
    db,connection=store
    native.apply_candidate(db,connection,small(),[]);db.flush()
    service=db.scalar(select(CustomerService).order_by(CustomerService.id))
    item=db.scalar(select(PowercodeObservation).where(PowercodeObservation.kind=='assignment',PowercodeObservation.service_id==service.id))
    assert read(item)['variants']
    item.digest='0'*64
    with pytest.raises(ValueError,match='evidence unavailable'):
        read(item)
    from app.customers.powercode_native_api import review,Review
    with pytest.raises(ValueError,match='evidence unavailable'):
        review(db,db.get(User,connection.updated_by),Review(kind='assignment',external_id=item.external_id,digest=item.digest,service_id=service.id))
    result=profile(db,service.id,[])
    assert result['status']=='unavailable' and not result['findings']
    assert result['support_ticket_count'] is None


def test_bulk_inventory_does_not_clear_or_claim_unsynchronized_ticket_evidence(store):
    db,connection=store
    source=small()
    native.apply_candidate(db,connection,source,source['tickets'][:3]);db.flush()
    native.apply_candidate(db,connection,source,None);db.flush()
    assert connection.native_state['counts']['tickets']==3
    assert db.scalar(select(func.count()).select_from(PowercodeObservation).where(PowercodeObservation.kind=='ticket'))==3
    assert 'ticket_last_success' not in connection.native_state


@pytest.fixture
def store(pg_database, tmp_path, monkeypatch):
    path = tmp_path / 'owned.key'
    path.write_bytes(Fernet.generate_key()); path.chmod(0o600)
    monkeypatch.setattr(settings, 'notifications_vault_key_file', str(path))
    monkeypatch.setattr(settings, 'sms_callback_key_file', str(path))
    monkeypatch.setattr(settings, 'signup_pii_key_file', str(path))
    monkeypatch.setattr(settings, 'customer_pii_encryption_enabled', True)
    engine, _ = pg_database
    with Session(engine) as db:
        user = User(username=uuid4().hex, email=uuid4().hex+'@example.invalid', password_hash='synthetic', role='admin')
        db.add(user); db.flush()
        connection = PowercodeConnection(id=1, updated_by=user.id, source_key=str(uuid4()), native_options={
            'reviewed_billing_status': {'Active': 'active'}, 'configured_unit': 'kbps', 'maxin_direction': 'download'})
        db.add(connection); db.flush()
        yield db, connection
        db.rollback()


def small():
    source = inventory()
    source['accounts'] = source['accounts'][:2]
    source['directory'] = source['directory'][:2] + source['directory'][:1]
    source['equipment'], source['sites'] = source['equipment'][:3], source['sites'][:2]
    return source


def test_minimized_encrypted_source_reuses_canonical_services_and_preserves_missing(store):
    db, connection = store
    source = small()
    result = native.apply_candidate(db, connection, source, source['tickets'][:3])
    db.flush()
    assert result['customers'] == 2 and result['services'] == 2
    assert db.scalar(select(func.count()).select_from(Ticket)) == 0
    assert connection.native_state['duplicate_directory_rows'] == 1
    records = list(db.scalars(select(PowercodeObservation)))
    for item in records:
        assert CANARY not in str(crypto.unseal(item, item.pii_ciphertext))
        assert 'Synthetic' not in item.pii_ciphertext
    customers = list(db.scalars(select(CustomerAccount)))
    assert all(c.sms_consent == 'unknown' and not c.sms_opt_out for c in customers)
    customers[0].sms_opt_out = True
    original_services = list(db.scalars(select(CustomerService)))
    assert all(s.monthly_recurring is None and s.mapping_state == 'unknown' for s in original_services)
    assert all(s.download_mbps is not None for s in original_services)
    native.apply_candidate(db, connection, source, source['tickets'][:3])
    db.flush()
    assert db.scalar(select(func.count()).select_from(CustomerService)) == 2
    assert customers[0].sms_opt_out
    assert db.execute(text('SELECT name FROM customer_accounts LIMIT 1')).scalar().startswith('nocpii1:')
    partial = deepcopy(source)
    partial['accounts'], partial['directory'] = source['accounts'][:1], source['directory'][:1]
    native.apply_candidate(db, connection, partial, [])
    assert all(s.source_deleted_at is None for s in original_services)


def test_duplicate_existing_contact_requires_review_not_automatic_merge(store):
    from datetime import datetime, timezone
    db, connection = store
    stamp = datetime.now(timezone.utc)
    db.add(CustomerAccount(external_id='reviewed-csv', name='Existing synthetic customer', phone='+15550000001',
        source_updated_at=stamp, last_synced_at=stamp))
    db.flush()
    result = native.apply_candidate(db, connection, small(), [])
    assert result['customers'] == 1 and result['association_review'] == 1
    assert db.scalar(select(func.count()).select_from(CustomerAccount)) == 2


def test_reviewed_existing_customer_requires_service_review_instead_of_duplicate_crm_service(store):
    from datetime import datetime, timezone
    from app.customers.powercode_native_api import Review, review
    db, connection = store
    stamp = datetime.now(timezone.utc)
    existing = CustomerAccount(external_id='imported-existing', phone='+15550000001', source_updated_at=stamp,last_synced_at=stamp)
    db.add(existing);db.flush()
    legacy = CustomerService(external_id='existing-service',customer_id=existing.id,status='active',service_type='wireless',source_updated_at=stamp,last_synced_at=stamp)
    db.add(legacy);db.flush()
    source=small();native.apply_candidate(db,connection,source,[]);db.flush()
    customer=db.get(PowercodeObservation,(connection.source_key,'customer','1'))
    admin=db.get(User,connection.updated_by)
    review(db,admin,Review(kind='customer',external_id='1',digest=customer.digest,customer_id=existing.id))
    native.apply_candidate(db,connection,source,[]);db.flush()
    assignment=db.get(PowercodeObservation,(connection.source_key,'assignment','1'))
    assert assignment.service_id is None and assignment.review_state=='canonical_service_association_required'
    before=db.scalar(select(func.count()).select_from(CustomerService))
    review(db,admin,Review(kind='assignment',external_id='1',digest=assignment.digest,service_id=legacy.id))
    native.apply_candidate(db,connection,source,[]);db.flush()
    assert db.scalar(select(func.count()).select_from(CustomerService))==before
    assert assignment.service_id==legacy.id and legacy.source_refs['powercode']['assignment_id']=='1'


def test_encryption_activation_required_before_native_ingestion(store, monkeypatch):
    db, connection = store
    monkeypatch.setattr(settings, 'customer_pii_encryption_enabled', False)
    with pytest.raises(ValueError, match='encryption'):
        native.apply_candidate(db, connection, small(), [])
    assert db.scalar(select(func.count()).select_from(PowercodeObservation)) == 0


def test_unknown_billing_status_is_not_fabricated_as_active(store):
    db, connection = store
    connection.native_options = {}
    native.apply_candidate(db, connection, small(), [])
    db.flush()
    assert set(db.scalars(select(CustomerService.status))) == {'unknown'}
    assert set(db.scalars(select(CustomerService.download_mbps))) == {None}


def test_health_comparison_uses_configured_limits_and_stale_evidence_is_not_current(store):
    from datetime import datetime, timezone, timedelta
    from app.customers.powercode_health import profile
    db, connection = store
    native.apply_candidate(db, connection, small(), [])
    db.flush()
    service = db.scalar(select(CustomerService).order_by(CustomerService.id))
    evidence = [{'freshness': 'current', 'metrics': {'configured_mbps': {'down': 1, 'up': 1}, 'throughput_mbps': {'down': 0, 'up': 0}}}]
    current = profile(db, service.id, evidence)
    assert current['status']=='current' and len(current['findings'])==2
    assert all(f['pattern']=='configured_shaping_difference' and not f['automatic_changes_allowed'] for f in current['findings'])
    assert not profile(db, service.id, [{**evidence[0], 'freshness': 'stale_or_unavailable'}])['findings']
    assert not profile(db, service.id, [{'freshness':'current','metrics':None}])['findings']
    later = profile(db, service.id, evidence, at=datetime.now(timezone.utc)+timedelta(hours=2))
    assert later['status']=='stale' and not later['findings']


def test_source_scoped_review_and_no_external_ticket_mutations(store):
    from app.customers.powercode_native_api import Review, review
    db, connection = store
    native.apply_candidate(db, connection, small(), [])
    db.flush()
    row = db.scalar(select(PowercodeObservation).where(PowercodeObservation.kind=='customer'))
    admin = db.get(User, connection.updated_by)
    with pytest.raises(ValueError, match='changed'):
        review(db, admin, Review(kind='customer', external_id=row.external_id, digest='0'*64, customer_id=row.customer_id))
    with pytest.raises(PermissionError):
        review(db, type('Technician', (), {'role':'technician'})(), Review(kind='customer', external_id=row.external_id, digest=row.digest, customer_id=row.customer_id))
    result = review(db, admin, Review(kind='customer', external_id=row.external_id, digest=row.digest, customer_id=row.customer_id))
    other=CustomerAccount(external_id='synthetic-reassociation-target',name='Synthetic reassociation target',source_updated_at=row.observed_at,last_synced_at=row.observed_at)
    db.add(other);db.flush()
    with pytest.raises(ValueError,match='reviewed reassociation'):
        review(db,admin,Review(kind='customer',external_id=row.external_id,digest=row.digest,customer_id=other.id))
    assert result == {'reviewed': True, 'external_changes': False}


def test_configuration_validation_and_offline_activation_rejection(store, monkeypatch):
    from app.customers.powercode_native_api import NativeConfiguration, configure
    from pydantic import ValidationError
    db, connection = store
    with pytest.raises(ValidationError):
        NativeConfiguration(expected_revision=1,endpoint='http://invalid.test',address='10.254.0.2',server_timezone='UTC')
    with pytest.raises(ValidationError):
        NativeConfiguration(expected_revision=1,endpoint='https://synthetic.invalid',address='10.254.0.2',server_timezone='Unsupported/Zone')
    monkeypatch.setattr(settings, 'offline_mode', True)
    monkeypatch.setattr(settings, 'powercode_native_enabled', False)
    body=NativeConfiguration(expected_revision=connection.revision, endpoint='https://synthetic.invalid',address='10.254.0.2',server_timezone='UTC',emergency_disabled=False)
    with pytest.raises(ValueError, match='authorized'):
        configure(db, db.get(User, connection.updated_by), body)


def test_cross_account_assignment_identity_and_active_filter_conflicts_are_rejected(store):
    from app.integrations.read_only import IntegrationFailure
    db,connection=store
    source=small()
    source['accounts'][1]['services'][0]['ID']=source['accounts'][0]['services'][0]['ID']
    with pytest.raises(IntegrationFailure,match='invalid_response'):
        native.apply_candidate(db,connection,source,[])
    assert db.scalar(select(func.count()).select_from(CustomerAccount))==0
    source=small()
    for row in source['directory']:
        if row['id']==1:row['status']='Unknown'
    native.apply_candidate(db,connection,source,[]);db.flush()
    assert db.scalar(select(func.count()).select_from(CustomerAccount))==1
    assert db.get(PowercodeObservation,(connection.source_key,'customer','1')).review_state=='account_status_review_required'
    source=small();source['accounts'][0]['Status']=7
    native.apply_candidate(db,connection,source,[]);db.flush()
    assert db.scalar(select(func.count()).select_from(CustomerAccount))==2
    from app.customers.powercode_evidence import read
    assert read(db.get(PowercodeObservation,(connection.source_key,'customer','1')))['variants'][0]['Status']==7


def test_changed_infrastructure_source_invalidates_prior_mapping_review(store):
    db,connection=store
    source=small();native.apply_candidate(db,connection,source,[]);db.flush()
    item=db.get(PowercodeObservation,(connection.source_key,'equipment','1'))
    item.review_state='administrator_reviewed';item.reviewed_by=connection.updated_by
    source['equipment'][0]['mac_address']='02:00:00:00:00:ff'
    native.apply_candidate(db,connection,source,[]);db.flush()
    assert item.review_state=='source_changed_review_required'
    assert item.reviewed_by is None and item.device_id is None and item.site_id is None


def test_account_directory_address_is_not_an_invented_multi_service_location(store):
    db,connection=store
    source=small()
    additional=deepcopy(source['accounts'][0]['services'][0]);additional['ID']=9000
    source['accounts'][0]['services'].append(additional)
    native.apply_candidate(db,connection,source,[]);db.flush()
    services=list(db.scalars(select(CustomerService).order_by(CustomerService.id)))
    assert len(services)==3 and all(item.address is None for item in services)
    services[0].address='Synthetic independently reviewed service location'
    for row in source['directory']:
        if row['id']==1:row['address']='Different synthetic account mailing address'
    native.apply_candidate(db,connection,source,[]);db.flush()
    assert services[0].address=='Synthetic independently reviewed service location'
    assert all(item.address is None for item in services[1:])


def test_conflicting_assignment_stays_unknown_in_profile_and_fleet_projection(store):
    from datetime import datetime,timezone
    from app.customers.powercode_health import profile,association_current
    db,connection=store
    source=small();native.apply_candidate(db,connection,source,[]);db.flush()
    service=db.scalar(select(CustomerService).order_by(CustomerService.id))
    before=db.scalar(select(association_current(CustomerService,CustomerAccount,datetime.now(timezone.utc))).select_from(CustomerService).join(CustomerAccount).where(CustomerService.id==service.id))
    assert before is True
    conflict=deepcopy(source['accounts'][0]['services'][0]);conflict['BillingStatus']='Different unreviewed value'
    source['accounts'][0]['services'].append(conflict)
    native.apply_candidate(db,connection,source,[]);db.flush()
    assert profile(db,service.id,[])['status']=='stale_or_conflicting'
    from app.customers.powercode_native_api import review,Review
    row=db.scalar(select(PowercodeObservation).where(PowercodeObservation.kind=='assignment',PowercodeObservation.service_id==service.id))
    with pytest.raises(ValueError,match='Fresh authoritative'):
        review(db,db.get(User,connection.updated_by),Review(kind='assignment',external_id=row.external_id,digest=row.digest,service_id=service.id))
    current=db.scalar(select(association_current(CustomerService,CustomerAccount,datetime.now(timezone.utc))).select_from(CustomerService).join(CustomerAccount).where(CustomerService.id==service.id))
    assert current is False


def test_interpretation_change_requires_fresh_source_and_resets_local_ticket_cursor(store):
    from app.customers.powercode_health import profile
    from app.customers.powercode_native_api import configure,NativeConfiguration,Review,review
    db,connection=store
    connection.endpoint=connection.allowed_origin='https://powercode.synthetic.invalid:444'
    connection.native_options={**connection.native_options,'address':'10.254.0.2','server_timezone':'UTC'}
    native.apply_candidate(db,connection,small(),[]);db.flush()
    connection.native_state={**connection.native_state,'ticket_cursor':'2026-12-26 10:00:00','ticket_last_success':'2026-12-26T12:00:00+00:00'}
    service=db.scalar(select(CustomerService).order_by(CustomerService.id));admin=db.get(User,connection.updated_by)
    body=NativeConfiguration(expected_revision=connection.revision,endpoint=connection.endpoint,address='10.254.0.2',
        server_timezone='America/New_York',emergency_disabled=True,configured_unit='unreviewed')
    configure(db,admin,body)
    assert connection.native_state['inventory_refresh_required']
    assert connection.native_state['ticket_cursor'] is None and connection.native_state['ticket_last_success'] is None
    assert profile(db,service.id,[])['status']=='stale_or_conflicting'
    row=db.scalar(select(PowercodeObservation).where(PowercodeObservation.kind=='assignment',PowercodeObservation.service_id==service.id))
    with pytest.raises(ValueError,match='Fresh authoritative'):
        review(db,admin,Review(kind='assignment',external_id=row.external_id,digest=row.digest,service_id=service.id))
    native.apply_candidate(db,connection,small(),[]);db.flush()
    assert not connection.native_state['inventory_refresh_required']
    assert service.download_mbps is None and service.status=='unknown'
