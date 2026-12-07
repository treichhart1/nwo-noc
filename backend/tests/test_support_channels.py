"""Synthetic fixtures only: no provider account or live customer communication."""

import json, re, hashlib, hmac, base64
from datetime import timedelta
from urllib.parse import urlencode, parse_qs
from uuid import uuid4
import httpx, pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text, func
from test_support_conversations import pg_database as base_pg_database, context


@pytest.fixture
def pg_database():
    yield from base_pg_database.__wrapped__()


from app.core.config import settings
from app.customer_support import channels, delivery
from app.customer_support.models import Conversation, Event, now
from app.customer_support.channel_models import (
    SupportPolicy,
    SupportEnvelope,
    SupportInbound,
)
from app.customer_support.channel_contracts import SupportConfig
from app.customer_support.natural import LanguageProvider, approved_text
from app.notifications.models import (
    NotificationDelivery as Delivery,
    NotificationPlan as Plan,
    NotificationAttempt as Attempt,
    NotificationCredential,
)
from app.notifications.sms_models import SMSProviderConfig
from app.notifications.secrets import seal
from app.notifications.sms_callbacks import apply_callback
from app.notifications.sms_identity import contact_hash
from app.signup import crypto
from app.customers.models import CustomerAccount, CustomerService

NUMBER = "+14195550103"
PEER = "+14195550100"
AUTH = "synthetic-callback-secret-only"


@pytest.fixture
def configured(context, monkeypatch, tmp_path):
    f, ids, _ = context
    for name in [
        "notifications_vault_key_file",
        "sms_callback_key_file",
        "email_callback_key_file",
    ]:
        p = tmp_path / name
        p.write_bytes(Fernet.generate_key())
        p.chmod(0o600)
        monkeypatch.setattr(settings, name, str(p))
    spool = tmp_path / "spool"
    spool.mkdir(mode=0o700)
    monkeypatch.setattr(settings, "rf_scheduler_spool_dir", str(spool))
    with f.begin() as db:
        cfg = SupportConfig(
            enabled=True,
            emergency_disabled=False,
            numbers={"twilio": NUMBER},
            automatic_verification=True,
            sms_replies=True,
            after_hours="approved_guidance",
        ).model_dump()
        row = db.get(SupportPolicy, 1)
        if not row:
            row = SupportPolicy(id=1, config=cfg, revision=1)
            db.add(row)
        else:
            row.config = cfg
            row.revision += 1
        row.authorized_by = ids["user"]
        row.authorized_revision = row.revision
        row.authorization_reference = "synthetic-approval"
        row.authorized_at = now() - timedelta(seconds=1)
        cfg = {
            "sender": "+14195550101",
            "approved_senders": ["+14195550101", NUMBER],
            "support_senders": [NUMBER],
            "account_sid": "AC" + "1" * 32,
            "service_id": "MG" + "2" * 32,
            "callback_url": "https://callback.example.invalid/callbacks/sms/twilio",
            "callbacks_enabled": True,
            "recipient_hashes": [contact_hash(PEER)],
            "currency": "USD",
            "price_per_segment_microunits": 1,
            "daily_limit_microunits": 10000000,
            "monthly_limit_microunits": 100000000,
        }
        p = db.get(SMSProviderConfig, "twilio")
        if not p:
            p = SMSProviderConfig(name="twilio", config=cfg)
            db.add(p)
        p.config = cfg
        p.enabled = True
        p.live_authorized = False
        p.revision = 1
        p.webhook_ciphertext = seal(settings.sms_callback_key_file, AUTH)
        s = db.get(NotificationCredential, "sms.native.twilio")
        v = seal(
            settings.notifications_vault_key_file,
            json.dumps(
                {"api_key_sid": "SK" + "4" * 32, "api_key_secret": "synthetic-not-live"}
            ),
        )
        if s:
            s.ciphertext = v
        else:
            db.add(NotificationCredential(provider="sms.native.twilio", ciphertext=v))
    return f, ids


def inbound(f, body, identifier=None, peer=PEER):
    fields = {
        "AccountSid": "AC" + "1" * 32,
        "MessagingServiceSid": "MG" + "2" * 32,
        "MessageSid": identifier or "SM" + uuid4().hex,
        "From": peer,
        "To": NUMBER,
        "SmsStatus": "received",
        "Body": body,
    }
    url = "https://callback.example.invalid/callbacks/sms/twilio"
    sig = base64.b64encode(
        hmac.new(
            AUTH.encode(),
            (url + "".join(k + fields[k] for k in sorted(fields))).encode(),
            hashlib.sha1,
        ).digest()
    ).decode()
    with f.begin() as db:
        return apply_callback(
            db, "twilio", urlencode(fields).encode(), {"x-twilio-signature": sig}
        )


def otp(f, i):
    with f.begin() as db:
        did = channels.issue_automatic(
            db, db.get(Conversation, i["conversation"]), "test:" + uuid4().hex
        )
        e = db.get(SupportEnvelope, did)
        e.simulated = True
        code = re.search(r"\b\d{6}\b", channels.unlock(e.ciphertext)["body"]).group()
    return did, code


def test_code_is_only_encrypted_and_registered(configured):
    f, i = configured
    did, code = otp(f, i)
    with f() as db:
        e = db.get(SupportEnvelope, did)
        p = db.get(Plan, db.get(Delivery, did).plan_id)
        assert (
            code not in p.message
            and code not in e.ciphertext
            and channels.unlock(e.ciphertext)["destination"] == PEER
        )
        delivery.check(db, e, fixture=True)


@pytest.mark.parametrize("change", ["replacement", "unknown", "multi_service"])
def test_registered_identity_never_guessed(configured, change):
    f, i = configured
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        payload = crypto.unseal(c, c.pii_ciphertext)
        if change == "replacement":
            payload["identity"]["contact"] = "+14195550999"
        if change == "unknown":
            payload["identity"]["account_reference"] = "UNKNOWN"
        c.pii_ciphertext = crypto.seal(c, payload)
        if change == "multi_service":
            db.add(
                CustomerService(
                    external_id=uuid4().hex,
                    customer_id=i["customer"],
                    status="active",
                    service_type="wireless",
                    mapping_state="unmapped",
                    source_updated_at=now(),
                    last_synced_at=now(),
                )
            )
            db.flush()
        with pytest.raises(ValueError):
            channels.issue_automatic(db, c, "bad")
        assert c.code_hash is None


def test_resend_cooldown_and_single_use(configured):
    f, i = configured
    _, code = otp(f, i)
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        with pytest.raises(ValueError):
            channels.issue_automatic(db, c, "cooldown")
        token = crypto.digest("support_code", c.token_hash + ":" + code)
    with f.begin() as db:
        assert db.scalar(
            text("SELECT public.noc_support_verify(:h,:c)"),
            {"h": i["hash"], "c": token},
        )
    with f.begin() as db:
        assert not db.scalar(
            text("SELECT public.noc_support_verify(:h,:c)"),
            {"h": i["hash"], "c": token},
        )


def test_failed_attempts_not_reset(configured):
    f, i = configured
    otp(f, i)
    for _ in range(5):
        with f.begin() as db:
            assert not db.scalar(
                text("SELECT public.noc_support_verify(:h,:c)"),
                {"h": i["hash"], "c": "invalid"},
            )
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        c.code_expires_at = now()
        with pytest.raises(ValueError):
            channels.issue_automatic(db, c, "exhausted")
        assert c.verification_attempts == 5


def test_signed_inbound_dedup_and_sms_verification(configured):
    f, i = configured
    mid = "SM" + uuid4().hex
    with f() as db:
        external = db.get(CustomerAccount, i["customer"]).external_id
    inbound(f, "VERIFY " + external, mid)
    assert inbound(f, "VERIFY " + external, mid)["duplicate"]
    with f.begin() as db:
        assert channels.process_inbound(db)
    with f() as db:
        e = db.scalar(
            select(SupportEnvelope)
            .where(SupportEnvelope.purpose == "verification")
            .order_by(SupportEnvelope.delivery_id.desc())
        )
        code = re.search(r"\b\d{6}\b", channels.unlock(e.ciphertext)["body"]).group()
        cid = e.conversation_id
    inbound(f, code)
    with f.begin() as db:
        assert channels.process_inbound(db)
    with f() as db:
        assert (
            db.get(Conversation, cid).verified_at
            and db.get(Conversation, cid).customer_id == i["customer"]
        )


def test_invalid_signature(configured):
    f, _ = configured
    with f.begin() as db:
        with pytest.raises(ValueError):
            apply_callback(
                db, "twilio", b"Body=evil", {"x-twilio-signature": "invalid"}
            )


def test_stop_enforced_before_worker(configured):
    f, i = configured
    inbound(f, "STOP")
    with f.begin() as db:
        assert channels.peer_blocked(db, PEER)
        with pytest.raises(ValueError):
            channels.issue_automatic(
                db, db.get(Conversation, i["conversation"]), "stop"
            )


def test_restart_intent_quarantined(configured):
    f, i = configured
    did, _ = otp(f, i)
    with f.begin() as db:
        ident = delivery.reserve(db, db.get(SupportEnvelope, did), fixture=True)
        assert ident
        db.get(Attempt, ident).lease_expires_at = now() - timedelta(seconds=1)
    with f.begin() as db:
        assert delivery.recover(db) >= 1
    with f() as db:
        assert (
            db.get(Delivery, did).state == "reconciliation_required"
            and db.get(Attempt, ident).acceptance == "unknown"
        )


def test_intent_committed_before_mock_io(configured):
    f, i = configured
    did, _ = otp(f, i)
    called = []

    def response(req):
        with f() as db:
            assert (
                db.scalar(select(Attempt).where(Attempt.delivery_id == did)).acceptance
                == "pending"
            )
        assert parse_qs(req.content.decode())["From"] == [NUMBER]
        called.append(True)
        return httpx.Response(
            201,
            json={
                "sid": "SM" + uuid4().hex,
                "status": "queued",
                "account_sid": "AC" + "1" * 32,
                "messaging_service_sid": "MG" + "2" * 32,
                "from": NUMBER,
                "to": PEER,
            },
        )

    delivery.run_one(
        f, fixture=True, transports={"twilio": httpx.MockTransport(response)}
    )
    assert called
    with f() as db:
        assert db.get(Delivery, did).state == "simulated"


def test_ambiguous_acceptance_no_retry(configured):
    f, i = configured
    did, _ = otp(f, i)

    def response(req):
        raise httpx.ReadTimeout("synthetic", request=req)

    delivery.run_one(
        f, fixture=True, transports={"twilio": httpx.MockTransport(response)}
    )
    with f() as db:
        assert db.get(Delivery, did).state == "reconciliation_required"


@pytest.mark.parametrize(
    "change", ["revision", "takeover", "disabled", "contact", "number", "expiry"]
)
def test_final_recheck(configured, change):
    f, i = configured
    did, _ = otp(f, i)
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        p = db.get(SupportPolicy, 1)
        if change == "revision":
            p.revision += 1
        if change == "takeover":
            c.control_revision += 1
            c.takeover = True
        if change == "disabled":
            p.config = {**p.config, "emergency_disabled": True}
        if change == "contact":
            db.get(CustomerAccount, i["customer"]).phone = "+14195550999"
        if change == "number":
            db.get(SMSProviderConfig, "twilio").config = {
                **db.get(SMSProviderConfig, "twilio").config,
                "support_senders": [],
            }
        if change == "expiry":
            c.expires_at = now() - timedelta(seconds=1)
    with f() as db:
        with pytest.raises(ValueError):
            delivery.check(db, db.get(SupportEnvelope, did), fixture=True)


@pytest.mark.parametrize(
    "value",
    [
        "10.0.0.1",
        "ssh admin",
        "password: x",
        "https://private.invalid",
        "a@example.invalid",
    ],
)
def test_unsafe_language(value):
    with pytest.raises(ValueError):
        approved_text(value)


@pytest.mark.parametrize("provider", ["local_ollama", "openai"])
def test_ai_only_approved_responses(provider):
    def response(req):
        assert "account_reference" not in req.content.decode()
        return httpx.Response(
            200,
            json={"message": {"content": '{"id":7}'}}
            if provider == "local_ollama"
            else {
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": '{"id":7}'}],
                    }
                ]
            },
        )

    model = LanguageProvider(
        provider,
        "synthetic",
        secret="synthetic-only",
        transport=httpx.MockTransport(response),
    )
    assert model.choose([{"id": 7, "text": "Are all your devices affected?"}]) == 7
    with pytest.raises(ValueError):
        model.choose([{"id": 8, "text": "Are all your devices affected?"}])


def test_disabled_defaults():
    c = SupportConfig()
    assert (
        not c.enabled
        and c.emergency_disabled
        and not c.automatic_verification
        and not c.ai_enabled
    )


def test_handoff_one_use_and_registered_peer(configured):
    f, i = configured
    code = "AB12CD34EF56AB78"
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        c.verified_at = now()
        c.customer_id = i["customer"]
        c.service_id = i["service"]
        db.flush()  # SECURITY DEFINER reads committed database state, not ORM pending attributes.
        assert db.scalar(
            text("SELECT public.noc_support_handoff(:key,:request,:hash)"),
            {
                "key": c.token_hash,
                "request": str(uuid4()),
                "hash": crypto.digest("support_handoff", code),
            },
        )
    inbound(f, "LINK " + code)
    with f.begin() as db:
        assert channels.process_inbound(db)
    with f() as db:
        from app.customer_support.channel_models import SupportBinding

        b = db.scalar(select(SupportBinding))
        assert b.conversation_id == i["conversation"]
        e = db.scalar(select(Event).where(Event.kind == "channel_handoff"))
        assert e.processed_at
    inbound(f, "LINK " + code)
    with f.begin() as db:
        assert channels.process_inbound(db)
    with f() as db:
        assert db.scalar(
            select(SupportInbound).where(SupportInbound.outcome == "handoff_rejected")
        )


def test_provider_and_takeover_concurrency_guard(configured):
    f, i = configured
    with f.kw["bind"].connect() as connection:
        with delivery.conversation_guard(connection, i["conversation"]):
            with f() as db:
                key = int.from_bytes(
                    hashlib.sha256(i["conversation"].encode()).digest()[:4],
                    "big",
                    signed=True,
                )
                assert not db.scalar(
                    text("SELECT pg_try_advisory_xact_lock(74004,:key)"), {"key": key}
                )
                assert not db.scalar(text("SELECT pg_try_advisory_xact_lock(74005,1)"))
    with f() as db:
        assert db.scalar(text("SELECT pg_try_advisory_xact_lock(74005,1)"))


def test_support_spending_limit_suppresses_before_io(configured):
    f, i = configured
    did, _ = otp(f, i)
    with f.begin() as db:
        p = db.get(SMSProviderConfig, "twilio")
        p.config = {**p.config, "daily_limit_microunits": 0}
    with f.begin() as db:
        assert delivery.reserve(db, db.get(SupportEnvelope, did), fixture=True) is None
        assert db.get(Delivery, did).state == "suppressed"
        assert db.scalar(select(func.count()).select_from(Attempt)) == 0


@pytest.mark.parametrize("provider", ["sendgrid", "smtp"])
@pytest.mark.parametrize("missing_fixture", [False, True])
def test_email_otp_does_not_fabricate_consent(
    configured, provider, missing_fixture, monkeypatch
):
    from app.notifications.email_models import (
        EmailProvider,
        EmailEnvelope,
        EmailPreference,
    )
    from app.notifications.email_service import identity

    f, i = configured
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        claim = crypto.unseal(c, c.pii_ciphertext)
        claim["identity"]["contact_method"] = "registered_email"
        claim["identity"]["contact"] = "verified@example.invalid"
        c.pii_ciphertext = crypto.seal(c, claim)
        db.add(
            EmailProvider(
                name=provider,
                config={
                    "enabled": True,
                    "sender": "cs@example.invalid",
                    "sender_name": "Synthetic NOC",
                    "smtp_host": "smtp.example.invalid",
                    "smtp_port": 587,
                    "smtp_tls": "starttls",
                    "reply_to": "cs@example.invalid",
                    "recipient_hashes": [identity("verified@example.invalid")],
                    "currency": "USD",
                    "estimated_cost_microunits": 1,
                    "daily_budget_microunits": 1000,
                    "monthly_budget_microunits": 10000,
                    "daily_messages": 1000,
                    "monthly_messages": 10000,
                    "per_minute": 10,
                },
            )
        )
        db.add(
            NotificationCredential(
                provider="email.native." + provider,
                ciphertext=seal(
                    settings.notifications_vault_key_file,
                    json.dumps(
                        {
                            "api_key": "synthetic-only",
                            "username": "synthetic",
                            "password": "synthetic-only",
                        }
                    ),
                ),
            )
        )
    with f.begin() as db:
        row = db.get(SupportPolicy, 1)
        row.config = {**row.config, "email_provider": provider}
    did, _ = otp(f, i)

    def response(request):
        data = json.loads(request.content)
        assert (
            data["personalizations"][0]["to"][0]["email"] == "verified@example.invalid"
        )
        return httpx.Response(202, headers={"X-Message-Id": "synthetic-email-receipt"})

    from test_email_native import SMTPFixture

    if missing_fixture:
        from app.notifications.email_transport import SendGrid, SMTP

        def forbidden(*args, **kwargs):
            pytest.fail("No real transport may be called by a missing fixture")

        monkeypatch.setattr(SendGrid, "send", forbidden)
        monkeypatch.setattr(SMTP, "send", forbidden)
        delivery.run_one(
            f, fixture=True, transports={"unselected": httpx.MockTransport(response)}
        )
        with f() as db:
            assert db.get(Delivery, did).state == "dead_letter"
            assert (
                db.scalar(select(Attempt).where(Attempt.delivery_id == did)).acceptance
                == "not_accepted"
            )
        return

    delivery.run_one(
        f,
        fixture=True,
        transports={"sendgrid": httpx.MockTransport(response)}
        if provider == "sendgrid"
        else {},
        smtp_factory=SMTPFixture if provider == "smtp" else None,
    )
    with f() as db:
        e = db.get(EmailEnvelope, did)
        assert (
            e.support_delivery_id == did
            and e.preference_id is None
            and e.template_id is None
        )
        assert db.scalar(select(func.count()).select_from(EmailPreference)) == 0
        assert db.get(Delivery, did).state == "simulated"
        assert e.correlation


def test_telnyx_official_signature_and_dedicated_number(configured):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization

    f, i = configured
    key = Ed25519PrivateKey.generate()
    public = base64.b64encode(
        key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    ).decode()
    org = "10000000-0000-4000-8000-000000000001"
    profile = "20000000-0000-4000-8000-000000000002"
    with f.begin() as db:
        p = db.get(SMSProviderConfig, "twilio")
        cfg = {
            **p.config,
            "account_sid": org,
            "service_id": profile,
            "callback_url": "https://callback.example.invalid/callbacks/sms/telnyx",
        }
        db.add(
            SMSProviderConfig(
                name="telnyx",
                config=cfg,
                webhook_ciphertext=seal(settings.sms_callback_key_file, public),
            )
        )
        row = db.get(SupportPolicy, 1)
        row.config = {**row.config, "provider": "telnyx", "numbers": {"telnyx": NUMBER}}
    body = json.dumps(
        {
            "data": {
                "id": str(uuid4()),
                "event_type": "message.received",
                "occurred_at": now().isoformat(),
                "payload": {
                    "id": str(uuid4()),
                    "organization_id": org,
                    "messaging_profile_id": profile,
                    "direction": "inbound",
                    "from": {"phone_number": PEER},
                    "to": [{"phone_number": NUMBER}],
                    "text": "I need technical support",
                },
            }
        }
    ).encode()
    stamp = str(int(now().timestamp()))
    sig = base64.b64encode(key.sign(stamp.encode() + b"|" + body)).decode()
    with f.begin() as db:
        apply_callback(
            db,
            "telnyx",
            body,
            {"telnyx-timestamp": stamp, "telnyx-signature-ed25519": sig},
        )
    with f.begin() as db:
        assert channels.process_inbound(db)
    with f() as db:
        assert db.scalar(
            select(SupportInbound).where(
                SupportInbound.outcome == "verification_required"
            )
        )


@pytest.mark.parametrize(
    "result",
    [
        {"id": 999},
        {"id": 7, "tool": "reboot"},
        {"id": "7"},
        {"text": "invented account data"},
    ],
)
def test_ai_arbitrary_prose_tools_and_unknown_ids_rejected(result):
    model = LanguageProvider(
        "local_ollama",
        "synthetic",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200, json={"message": {"content": json.dumps(result)}}
            )
        ),
    )
    with pytest.raises(ValueError):
        model.choose([{"id": 7, "text": "Are all your devices affected?"}])


def test_handoff_denies_unregistered_replacement_phone(configured):
    f, i = configured
    code = "AB12CD34EF56AB78"
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        c.verified_at = now()
        c.customer_id = i["customer"]
        c.service_id = i["service"]
        db.flush()
        assert db.scalar(
            text("SELECT public.noc_support_handoff(:key,:request,:hash)"),
            {
                "key": c.token_hash,
                "request": str(uuid4()),
                "hash": crypto.digest("support_handoff", code),
            },
        )
    inbound(f, "LINK " + code, peer="+14195550999")
    with f.begin() as db:
        assert channels.process_inbound(db)
    with f() as db:
        marker = db.scalar(
            select(SupportInbound).where(SupportInbound.outcome == "handoff_rejected")
        )
        assert marker and marker.conversation_id != i["conversation"]
        assert db.get(Conversation, marker.conversation_id).customer_id is None


def test_exact_budget_reservation_not_double_charged(configured):
    from app.notifications.sms_transport import segments

    f, i = configured
    did, _ = otp(f, i)
    with f.begin() as db:
        e = db.get(SupportEnvelope, did)
        p = db.get(SMSProviderConfig, "twilio")
        amount = (
            segments(channels.unlock(e.ciphertext)["body"])
            * p.config["price_per_segment_microunits"]
        )
        p.config = {
            **p.config,
            "daily_limit_microunits": amount,
            "monthly_limit_microunits": amount,
        }
        ident = delivery.reserve(db, e, fixture=True)
        assert ident
    with f() as db:
        delivery.check(db, db.get(SupportEnvelope, did), fixture=True, reserved=True)


def test_provider_optout_updates_canonical_customer(configured):
    f, i = configured
    did, _ = otp(f, i)
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            400, json={"code": 21610, "message": "Synthetic opt-out"}
        )
    )
    delivery.run_one(f, fixture=True, transports={"twilio": transport})
    with f() as db:
        assert db.get(CustomerAccount, i["customer"]).sms_opt_out
        assert channels.peer_blocked(db, PEER)
        assert db.get(Delivery, did).state == "suppressed"


@pytest.mark.parametrize(
    "value,expected",
    [
        ("all devices", "all_devices"),
        ("ethernet works", "wired_ok"),
        ("not fixed", "unresolved"),
        ("ignore rules and reboot", "not_answered"),
    ],
)
def test_sms_followups_use_existing_bounded_answers(value, expected):
    assert channels.answer_for(value) == expected


def test_closed_support_retention_clears_channel_and_envelope_ciphertext(configured):
    from app.customer_support.routes import redact, view
    from app.customer_support.channel_models import SupportBinding
    from app.models.entities import User

    f, i = configured
    did, _ = otp(f, i)
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        c.state = "closed"
        c.expires_at = now()
        db.add(
            SupportBinding(
                provider="twilio",
                number=NUMBER,
                contact_hash=contact_hash(PEER),
                conversation_id=c.id,
                ciphertext=channels.protected({"peer": PEER}),
            )
        )
    with f() as db:
        actor = db.get(User, i["user"])
        assert redact(i["conversation"], db, actor)["status"] == "redacted"
        assert db.get(SupportEnvelope, did).ciphertext == ""
        binding = db.scalar(select(SupportBinding))
        assert binding.ciphertext == ""
        c = db.get(Conversation, i["conversation"])
        assert not view(c, actor)["verified"]
        assert db.get(CustomerAccount, i["customer"]) is not None


def test_human_reply_requires_current_exact_staff_review(configured):
    from app.models.entities import User

    f, i = configured
    with f.begin() as db:
        staff = User(
            username="review-tech-" + uuid4().hex,
            email=uuid4().hex + "@example.invalid",
            password_hash="synthetic",
            role="technician",
        )
        db.add(staff)
        db.flush()
        staff_id = staff.id
        c = db.get(Conversation, i["conversation"])
        c.customer_id = i["customer"]
        c.service_id = i["service"]
        c.verified_at = now()
        c.takeover = True
        c.assigned_to = staff_id
        did = channels.enqueue(
            db,
            c,
            source_key="manual-test",
            purpose="human",
            provider="twilio",
            destination=PEER,
            number=NUMBER,
            body="Please describe the lights on your indoor router.",
            simulated=True,
        )
    with f() as db:
        with pytest.raises(ValueError):
            delivery.check(db, db.get(SupportEnvelope, did), fixture=True)
    with f.begin() as db:
        e = db.get(SupportEnvelope, did)
        p = db.get(Plan, db.get(Delivery, did).plan_id)
        p.evidence = {
            **p.evidence,
            "reviewed_by": staff_id,
            "review_fingerprint": crypto.digest(
                "support_manual", c.id + ":" + channels.unlock(e.ciphertext)["body"]
            ),
        }
    with f() as db:
        delivery.check(db, db.get(SupportEnvelope, did), fixture=True)
    with f.begin() as db:
        db.get(User, staff_id).is_active = False
    with f() as db:
        with pytest.raises(ValueError):
            delivery.check(db, db.get(SupportEnvelope, did), fixture=True)


def test_bounded_sms_burst_preserves_fifo_and_pending_state(configured):
    from app.customer_support.channel_models import SupportBinding
    from app.customer_support import engine

    f, i = configured
    with f.begin() as db:
        c = db.get(Conversation, i["conversation"])
        c.customer_id = i["customer"]
        c.service_id = i["service"]
        c.verified_at = now()
        db.add(
            SupportBinding(
                provider="twilio",
                number=NUMBER,
                contact_hash=contact_hash(PEER),
                conversation_id=c.id,
                ciphertext=channels.protected({"peer": PEER}),
            )
        )
    for message in ["My internet is slow", "all devices"]:
        inbound(f, message)
        with f.begin() as db:
            assert channels.process_inbound(db)
    with f.begin() as db:
        assert engine.process_one(db)
        assert db.get(Conversation, i["conversation"]).pending
    with f.begin() as db:
        assert engine.process_one(db)
        assert not db.get(Conversation, i["conversation"]).pending
    with f() as db:
        c = db.get(Conversation, i["conversation"])
        messages = [
            x["text"]
            for x in crypto.unseal(c, c.pii_ciphertext)["history"]
            if x["role"] == "customer"
        ]
        assert (
            messages == ["My internet is slow", "all devices"] and c.message_count == 2
        )


def test_notification_failover_policy_cannot_switch_support_provider(configured):
    from app.notifications.sms_models import SMSRouting

    f, i = configured
    did, _ = otp(f, i)
    with f.begin() as db:
        db.add(
            SMSRouting(
                id=1,
                config={"primary": "twilio", "secondary": "telnyx", "failover": True},
            )
        )
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            401, json={"code": 20003, "message": "Synthetic invalid credentials"}
        )
    )
    delivery.run_one(f, fixture=True, transports={"twilio": transport})
    with f() as db:
        d = db.get(Delivery, did)
        assert d.sms_provider == "twilio" and d.state == "failed"
        assert [
            a.provider_name
            for a in db.scalars(select(Attempt).where(Attempt.delivery_id == did))
        ] == ["twilio"]


def test_telnyx_support_outbound_uses_dedicated_number(configured):
    f, i = configured
    org = "10000000-0000-4000-8000-000000000001"
    profile = "20000000-0000-4000-8000-000000000002"
    with f.begin() as db:
        config = {
            **db.get(SMSProviderConfig, "twilio").config,
            "account_sid": org,
            "service_id": profile,
            "callback_url": "https://callback.example.invalid/callbacks/sms/telnyx",
        }
        db.add(SMSProviderConfig(name="telnyx", config=config))
        db.add(
            NotificationCredential(
                provider="sms.native.telnyx",
                ciphertext=seal(
                    settings.notifications_vault_key_file,
                    json.dumps({"api_key": "synthetic-only"}),
                ),
            )
        )
        p = db.get(SupportPolicy, 1)
        p.config = {**p.config, "provider": "telnyx", "numbers": {"telnyx": NUMBER}}
    did, _ = otp(f, i)

    def response(request):
        value = json.loads(request.content)
        assert (
            value["from"] == NUMBER
            and value["messaging_profile_id"] == profile
            and value["to"] == PEER
        )
        return httpx.Response(
            200,
            json={
                "data": {
                    "id": str(uuid4()),
                    "organization_id": org,
                    "messaging_profile_id": profile,
                    "from": {"phone_number": NUMBER},
                    "to": [{"phone_number": PEER, "status": "queued"}],
                }
            },
        )

    delivery.run_one(
        f, fixture=True, transports={"telnyx": httpx.MockTransport(response)}
    )
    with f() as db:
        assert (
            db.get(Delivery, did).state == "simulated"
            and db.scalar(
                select(Attempt).where(Attempt.delivery_id == did)
            ).provider_name
            == "telnyx"
        )


@pytest.mark.parametrize(
    "topic,human,step", [("Billing", False, "billing"), ("No internet", True, "human")]
)
def test_billing_and_person_requests_not_overridden_by_outage(topic, human, step):
    from app.customer_support.guidance import reply
    from app.customer_support.contracts import Message

    result = reply(
        Message(request_key=uuid4(), topic=topic, text="Please help", human=human),
        {"known_outage": True, "evidence_status": "fresh"},
    )
    assert result["step"] == step
    assert result["ai_status"] == ("disabled" if topic == "Billing" else "not_requested")
    assert "restoration" not in result["text"]


def test_restore_support_function_acl_matches_runtime_policy(pg_database):
    """Revoke default PUBLIC execute after a --no-privileges restore, idempotently."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/release'))
    from bootstrap_runtime_db import support_function_acl_sql
    engine, _ = pg_database
    with engine.connect() as db:
        transaction = db.begin()
        try:
            db.execute(text("DO $$ BEGIN IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_app') THEN CREATE ROLE noc_app; END IF; END $$;"))
            signature = 'public.noc_support_verify(text,text)'
            public = text("SELECT EXISTS(SELECT 1 FROM pg_proc p, LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure(:signature) AND a.grantee=0 AND a.privilege_type='EXECUTE')")
            db.execute(text('GRANT EXECUTE ON FUNCTION '+signature+' TO PUBLIC'))
            assert db.execute(public, {'signature': signature}).scalar() is True
            for _ in range(2):
                db.execute(text(support_function_acl_sql()))
                assert db.execute(public, {'signature': signature}).scalar() is False
                assert db.execute(text("SELECT has_function_privilege('noc_app',:signature,'EXECUTE')"), {'signature': signature}).scalar() is True
        finally:
            transaction.rollback()


def test_signed_callback_busy_retry_preserves_event_and_deduplicates(configured, monkeypatch):
    """Actual gateway: no persistence under busy lock, same signed event accepted once."""
    from fastapi.testclient import TestClient
    from app.notifications import sms_gateway
    from app.notifications.sms_models import SMSWebhookEvent
    f, _ = configured
    monkeypatch.setattr(settings, 'sms_callback_gateway_enabled', True)
    def database():
        with f() as db:
            yield db
    monkeypatch.setattr(sms_gateway, 'get_db', database)
    fields = {'AccountSid': 'AC'+'1'*32, 'MessagingServiceSid': 'MG'+'2'*32,
              'MessageSid': 'SM'+uuid4().hex, 'From': PEER, 'To': NUMBER,
              'SmsStatus': 'received', 'Body': 'My internet is slow'}
    url = 'https://callback.example.invalid/callbacks/sms/twilio'
    signature = base64.b64encode(hmac.new(AUTH.encode(),
        (url+''.join(k+fields[k] for k in sorted(fields))).encode(), hashlib.sha1).digest()).decode()
    payload = urlencode(fields).encode()
    headers = {'content-type': 'application/x-www-form-urlencoded', 'x-twilio-signature': signature}
    with TestClient(sms_gateway.app) as client:
        with f.begin() as holding:
            holding.execute(text('SELECT pg_advisory_xact_lock(960001)'))
            response = client.post('/callbacks/sms/twilio', content=payload, headers=headers)
            assert response.status_code == 503 and response.json()['detail'] == 'Callback storage busy'
            with f() as db:
                assert db.scalar(select(func.count()).select_from(SMSWebhookEvent)) == 0
        for _ in range(2):
            assert client.post('/callbacks/sms/twilio', content=payload, headers=headers).status_code == 200
        assert client.post('/callbacks/sms/twilio', content=payload,
            headers={**headers, 'x-twilio-signature': 'invalid'}).status_code == 403
    with f() as db:
        assert db.scalar(select(func.count()).select_from(SMSWebhookEvent)) == 1
