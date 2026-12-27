"""Offline canonical-field encryption; no real customer material."""
import pytest
from cryptography.fernet import Fernet
from app.core.config import settings
from app.customers import private_fields as private
from tests.test_support_conversations import pg_database


@pytest.fixture
def vault(tmp_path, monkeypatch):
    path = tmp_path / 'vault.key'
    path.write_bytes(Fernet.generate_key())
    path.chmod(0o600)
    monkeypatch.setattr(settings, 'notifications_vault_key_file', str(path))
    monkeypatch.setattr(settings, 'sms_callback_key_file', str(path))
    monkeypatch.setattr(settings, 'customer_pii_encryption_enabled', True)
    return path


def test_encryption_exact_match_domain_separation_and_roundtrip(vault):
    value = '+15555550123'
    sealed = private.seal('customer.phone', value)
    assert sealed.startswith(private.VALID_PHONE)
    assert value not in sealed
    assert sealed == private.seal('customer.phone', value)
    assert private.unseal('customer.phone', sealed) == value
    with pytest.raises(ValueError):
        private.unseal('customer.email', sealed)


@pytest.mark.parametrize('value', ['bad\0input', 'x' * 8193, '\ud800'])
def test_invalid_private_content_rejected(vault, value):
    with pytest.raises(ValueError):
        private.seal('customer.name', value)


def test_key_loss_and_insecure_permissions_fail_closed(vault):
    sealed = private.seal('customer.email', 'synthetic@example.invalid')
    vault.chmod(0o644)
    with pytest.raises(ValueError):
        private.unseal('customer.email', sealed)


def test_legacy_read_and_offline_fixture_mode_are_explicit(vault, monkeypatch):
    assert private.unseal('customer.name', 'Legacy synthetic') == 'Legacy synthetic'
    monkeypatch.setattr(settings, 'customer_pii_encryption_enabled', False)
    assert private.PrivateText('customer.name').process_bind_param('Synthetic', None) == 'Synthetic'


def test_postgresql_encryption_lookup_backfill_and_transaction_rollback(pg_database, vault, monkeypatch):
    from datetime import datetime, timezone
    from sqlalchemy.orm import Session
    from sqlalchemy import select, text
    from app.customers.models import CustomerAccount
    engine, _ = pg_database
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(settings, 'offline_mode', True)
    with Session(engine) as db:
        item = CustomerAccount(external_id='private-fixture', name='Synthetic private name',
            phone='+15555550123', email='Synthetic@example.invalid', source_updated_at=now, last_synced_at=now)
        db.add(item)
        db.commit()
        stored = db.execute(text('SELECT name, phone, email FROM customer_accounts WHERE id=:id'), {'id': item.id}).one()
        assert all(v.startswith('nocpii1') for v in stored)
        assert db.scalar(select(CustomerAccount).where(CustomerAccount.phone == '+15555550123')).id == item.id
        assert db.scalar(select(CustomerAccount).where(private.email_match(CustomerAccount.email, CustomerAccount.email_identity, 'synthetic@example.invalid'))).id == item.id
        assert db.scalar(select(CustomerAccount).where(private.valid_phone_expression(CustomerAccount.phone))).id == item.id
        assert private.name_matches(db, 'PRIVATE name') == [item.id]
        assert private.remaining_plaintext(db) == 0
        # The established one-way callback capability also suppresses encrypted
        # canonical contacts; its public gateway receives no customer SELECT.
        from app.notifications.sms_identity import contact_hash
        from app.models.entities import User
        from app.notifications.models import NotificationPlan,NotificationRecipient,NotificationDelivery
        actor=User(username='private-stop-fixture',email='stop@example.invalid',password_hash='synthetic',role='admin')
        db.add(actor);db.flush()
        plan=NotificationPlan(dedupe_key='private-stop-fixture',kind='support_reply',severity='info',confidence='synthetic',
            status='draft',target={},evidence={},snapshot={},fingerprint='a'*64,created_by=actor.id,due_at=now,
            message='Synthetic encrypted-contact queue fixture',slack_payload={})
        db.add(plan);db.flush()
        recipient=NotificationRecipient(plan_id=plan.id,customer_id=item.id,service_ids=[],contact_hash=contact_hash(item.phone),state='eligible',reason='synthetic')
        db.add(recipient);db.flush()
        delivery=NotificationDelivery(plan_id=plan.id,channel='sms',recipient_key='private-stop-fixture',recipient_id=recipient.id,
            state='queued',next_attempt_at=now)
        db.add(delivery);db.flush()
        db.execute(text('SELECT public.noc_sms_enforce_opt_out(:phone,:at,:identity)'),
            {'phone':item.phone,'at':now,'identity':contact_hash(item.phone)})
        db.expire_all()
        assert db.get(CustomerAccount,item.id).sms_opt_out
        assert db.get(NotificationDelivery,delivery.id).state=='suppressed'
        assert db.get(NotificationDelivery,delivery.id).last_error=='verified_opt_out'
        assert db.scalar(text('SELECT count(*) FROM notification_suppressions WHERE customer_id=:id'),{'id':item.id})==1
        assert not db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure('public.noc_sms_enforce_opt_out(text,timestamptz,text)') AND a.grantee=0)"))
        db.execute(text("UPDATE customer_accounts SET name='Legacy synthetic name' WHERE id=:id"), {'id': item.id})
        db.commit()
        db.expire_all()
        assert private.remaining_plaintext(db) == 1
        assert private.backfill(db) == 1
        assert private.remaining_plaintext(db) == 0
        db.rollback()
        assert private.remaining_plaintext(db) == 1
        assert private.backfill(db) == 1
        db.commit()
        db.expire_all()
        assert db.get(CustomerAccount, item.id).name == 'Legacy synthetic name'
        assert private.remaining_plaintext(db) == 0
        # Turning off the setting must not silently downgrade migrated records.
        monkeypatch.setattr(settings,'customer_pii_encryption_enabled',False)
        item.name='Attempted plaintext downgrade'
        with pytest.raises(ValueError,match='must remain enabled'):
            db.flush()
        db.rollback()
        monkeypatch.setattr(settings,'customer_pii_encryption_enabled',True)
        assert db.get(CustomerAccount,item.id).name=='Legacy synthetic name'
