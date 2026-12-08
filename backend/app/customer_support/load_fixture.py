"""Bounded isolated support load alongside the unchanged monitoring acceptance.

Separate synthetic database on the SAME resource-limited durable PG instance.
No provider socket, model server, production customer or monitoring table edits.
"""

import json, signal, threading, time, secrets, tempfile, os
from pathlib import Path
from datetime import timedelta
from uuid import uuid4
from urllib.parse import urlencode
import hmac, hashlib, base64
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from cryptography.fernet import Fernet
from app.core.config import settings
from app.core.security import hash_password
from app.core.database import Base
from app.models.entities import User, Site, Device, TelemetrySample
from app.customers.models import CustomerAccount, CustomerService
from app.notifications.sms_models import SMSProviderConfig
from app.notifications.models import (
    NotificationCredential,
    NotificationDelivery,
    NotificationAttempt,
)
from app.notifications.secrets import seal
from app.notifications.sms_identity import contact_hash
from app.notifications.sms_callbacks import apply_callback
from app.signup import crypto
from app.signup.providers import isolated
from .models import Conversation, now
from .channel_models import (
    SupportPolicy,
    SupportBinding,
    SupportKnowledge,
    SupportInbound,
)
from .channel_contracts import SupportConfig
from .channels import protected, process_inbound
from .engine import process_one
from .delivery import run_one
from .fixture_transport import transports, language_provider


def main():
    if (
        not isolated()
        or not settings.customer_support_delivery_fixture
        or settings.database_url.rsplit("/", 1)[-1]
        not in {
            "noc_support_load",
            "noc_support_load_0",
            "noc_support_load_60",
            "noc_support_load_100",
            "noc_support_load_1000",
            "noc_support_load_2000",
        }
    ):
        raise SystemExit("Explicit separate isolated support fixture database required")
    root = Path(tempfile.mkdtemp(prefix="support-load-"))
    for field in [
        "signup_pii_key_file",
        "notifications_vault_key_file",
        "sms_callback_key_file",
        "email_callback_key_file",
    ]:
        p = root / field
        p.write_bytes(Fernet.generate_key())
        p.chmod(0o600)
        setattr(settings, field, str(p))
    settings.rf_scheduler_spool_dir = str(root)
    database = create_engine(
        settings.database_url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=1,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 3,
            "options": "-c statement_timeout=1000 -c lock_timeout=200",
        },
    )
    Base.metadata.create_all(database)
    factory = sessionmaker(database, expire_on_commit=False)
    number = "+14195550103"
    token = secrets.token_urlsafe(32)
    account_sid = "AC" + "1" * 32
    service_sid = "MG" + "2" * 32
    peers = []
    bindings = []
    with factory.begin() as db:
        actor = User(
            username="support-load",
            email="support-load@example.invalid",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="admin",
        )
        db.add(actor)
        site = Site(name="Separate synthetic support load")
        db.add(site)
        db.flush()
        for i in range(20):
            phone = f"+14195552{i:03}"
            device = Device(
                source="synthetic",
                external_id="support-load-" + str(i),
                name="Synthetic support device",
                wisp_site_id=site.id,
                monitor_status="up",
                monitor_last_checked_at=now(),
            )
            db.add(device)
            customer = CustomerAccount(
                external_id="SUPPORT-LOAD-" + str(i),
                name="Synthetic support load",
                phone=phone,
                source_updated_at=now(),
                last_synced_at=now(),
            )
            db.add(customer)
            db.flush()
            service = CustomerService(
                external_id="SUPPORT-LOAD-" + str(i),
                customer_id=customer.id,
                status="active",
                service_type="wireless",
                mapping_state="verified",
                device_id=device.id,
                site_id=site.id,
                source_updated_at=now(),
                last_synced_at=now(),
            )
            db.add(service)
            db.flush()
            c = Conversation(
                id=str(uuid4()),
                token_hash=crypto.digest("support_load", uuid4().hex),
                customer_id=customer.id,
                service_id=service.id,
                verified_at=now(),
                expires_at=now() + timedelta(minutes=30),
                state="verified",
            )
            crypto.initialize(
                c,
                {
                    "identity": {
                        "account_reference": customer.external_id,
                        "contact_method": "registered_phone",
                        "contact": phone,
                    },
                    "history": [],
                },
            )
            db.add(c)
            db.flush()
            peers.append((phone, device.id))
            # Verification is pre-established SYNTHETIC data; OTP acceptance is tested separately.
            bindings.append(
                SupportBinding(
                    provider="twilio",
                    number=number,
                    contact_hash=contact_hash(phone),
                    conversation_id=c.id,
                    ciphertext=protected({"peer": phone}),
                )
            )
        cfg = {
            "sender": "+14195550101",
            "approved_senders": ["+14195550101", number],
            "support_senders": [number],
            "account_sid": account_sid,
            "service_id": service_sid,
            "callback_url": "https://callbacks.example.invalid/callbacks/sms/twilio",
            "callbacks_enabled": True,
            "recipient_hashes": [contact_hash(p[0]) for p in peers],
            "currency": "USD",
            "price_per_segment_microunits": 1,
            "daily_limit_microunits": 1000000,
            "monthly_limit_microunits": 10000000,
        }
        db.add(
            SMSProviderConfig(
                name="twilio",
                config=cfg,
                revision=1,
                enabled=True,
                webhook_ciphertext=seal(settings.sms_callback_key_file, token),
            )
        )
        db.flush()
        db.add_all(bindings)
        db.add(
            NotificationCredential(
                provider="sms.native.twilio",
                ciphertext=seal(
                    settings.notifications_vault_key_file,
                    json.dumps(
                        {
                            "api_key_sid": "SK" + "3" * 32,
                            "api_key_secret": "synthetic-only",
                        }
                    ),
                ),
            )
        )
        policy = SupportConfig(
            enabled=True,
            emergency_disabled=False,
            numbers={"twilio": number},
            sms_replies=True,
            after_hours="approved_guidance",
            global_hourly_messages=200,
            ai_enabled=True,
            ai_provider="local_ollama",
            ai_daily_calls=1000,
            ai_cost_per_call_microunits=1,
            ai_daily_budget_microunits=10000,
        )
        db.add(
            SupportPolicy(
                id=1,
                config=policy.model_dump(),
                revision=1,
                authorized_revision=1,
                authorized_by=actor.id,
                authorization_reference="SYNTHETIC LOAD ONLY",
                authorized_at=now(),
            )
        )
        db.add(
            SupportKnowledge(
                topic="scope",
                text="Are all your devices affected, or only one? Human assistance is available on request.",
                source="Synthetic approved support knowledge",
                approved_by=actor.id,
            )
        )
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    started = time.monotonic()
    requests = 0
    errors = 0
    print(
        json.dumps(
            {
                "support_load_ready": True,
                "synthetic": True,
                "interval_seconds": 10,
                "provider_concurrency": 1,
                "ai_concurrency": 1,
                "database_pool_size": 1,
                "ai_budget_reservation_connections": 1,
            }
        ),
        flush=True,
    )
    while not stop.is_set():
        phone, device_id = peers[requests % len(peers)]
        fields = {
            "AccountSid": account_sid,
            "MessagingServiceSid": service_sid,
            "MessageSid": "SM" + uuid4().hex,
            "From": phone,
            "To": number,
            "SmsStatus": "received",
            "Body": "My internet is slow",
        }
        signature = base64.b64encode(
            hmac.new(
                token.encode(),
                (
                    cfg["callback_url"] + "".join(k + fields[k] for k in sorted(fields))
                ).encode(),
                hashlib.sha1,
            ).digest()
        ).decode()
        try:
            with factory.begin() as db:
                db.add(
                    TelemetrySample(
                        device_id=device_id,
                        sampled_at=now(),
                        latency_ms=12,
                        packet_loss_percent=0,
                        signal_dbm=-58,
                        raw_data={"synthetic": True},
                    )
                )
                apply_callback(
                    db,
                    "twilio",
                    urlencode(fields).encode(),
                    {"x-twilio-signature": signature},
                )
                process_inbound(db)
                process_one(
                    db,
                    language_provider=language_provider("synthetic-language-fixture"),
                )
            run_one(factory, fixture=True, transports=transports())
            requests += 1
        except Exception:
            errors += 1
            # Never print SQL, contacts, bodies, keys or provider exception details.
        stop.wait(10)
    with factory() as db:
        states = {
            s: n
            for s, n in db.execute(
                select(NotificationDelivery.state, func.count()).group_by(
                    NotificationDelivery.state
                )
            )
        }
        inbound = db.scalar(select(func.count()).select_from(SupportInbound))
        attempts = db.scalar(select(func.count()).select_from(NotificationAttempt))
        outcomes = dict(
            db.execute(
                select(SupportInbound.outcome, func.count()).group_by(
                    SupportInbound.outcome
                )
            ).all()
        )
        require_verified = os.environ.get("NOC_SUPPORT_LOAD_REQUIRE_VERIFIED") == "1"
        checked_out = database.pool.checkedout()
    result = {
        "support_load_complete": True,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "requests": requests,
        "inbound_outcomes": outcomes,
        "verified_workload_required": require_verified,
        "inbound_records": inbound,
        "attempts": attempts,
        "states": states,
        "errors": errors,
        "connections_checked_out_during_final_read": checked_out,
        "cpu_user_seconds": __import__("resource")
        .getrusage(__import__("resource").RUSAGE_SELF)
        .ru_utime,
        "cpu_system_seconds": __import__("resource")
        .getrusage(__import__("resource").RUSAGE_SELF)
        .ru_stime,
        "maximum_rss_kib": __import__("resource")
        .getrusage(__import__("resource").RUSAGE_SELF)
        .ru_maxrss,
        "connections_checked_out_after_read": database.pool.checkedout(),
        "status": "PASS"
        if database.pool.checkedout() == 0
        and requests > 0
        and errors == 0
        and states.get("simulated") == requests
        and inbound == requests
        and attempts == requests
        and (not require_verified or outcomes == {"message_retained": requests})
        else "FAIL",
        "scope": "Synthetic fixture; same durable PostgreSQL CPU/RAM/storage as monitoring; separate support database; no live AI/provider capacity certification",
    }
    print(json.dumps(result), flush=True)
    database.dispose()
    raise SystemExit(0 if result["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
