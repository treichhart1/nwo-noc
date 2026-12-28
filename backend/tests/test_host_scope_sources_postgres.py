"""The offline web application may approve only sources the signed scope names."""
import json

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

from app.core.config import settings
from app.core.host_scope import signed_source
from app.customer_health import service as health
from app.customer_health.models import HealthServer
from app.customer_health.routes import ServerInput, configure as configure_shaper
from app.customers import powercode_native_api as powercode
from app.integrations import uisp_servers as uisp
from app.integrations.read_only import IntegrationFailure
from app.models.entities import User
from test_rf_postgres_integration import postgres_db

SIGNED = {"uisp": [["https://east.example.invalid", "192.0.2.10"]], "libreqos": [["https://shaper.example.invalid", "192.0.2.11"]],
          "powercode": [["https://powercode.synthetic.invalid:444", "192.0.2.80"]]}


@pytest.fixture
def offline(postgres_db, monkeypatch, tmp_path):
    key = tmp_path / "vault"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    for name, value in {"offline_mode": True, "integrations_admin_approved": False, "uisp_servers_enabled": False, "libreqos_enabled": False,
                        "powercode_native_enabled": False, "uisp_allowed_origins": "", "libreqos_allowed_origins": "", "host_scope_origins": "",
                        "customer_pii_encryption_enabled": True, "notifications_vault_key_file": str(key), "signup_pii_key_file": str(key),
                        "sms_callback_key_file": str(key), "rf_scheduler_spool_dir": str(tmp_path / "spool")}.items():
        monkeypatch.setattr(settings, name, value)
    user = User(username="scope-admin", email="scope@example.invalid", password_hash="synthetic", role="admin")
    postgres_db.add(user)
    postgres_db.commit()
    return postgres_db, user, lambda named: monkeypatch.setattr(settings, "host_scope_origins", json.dumps(named) if named else "")


def test_uisp_server_approval_follows_the_signed_scope_and_never_collects_offline(offline):
    db, user, sign = offline
    uisp.configure(db, "east", {"name": "East", "origin": "https://east.example.invalid", "enabled": True}, user)
    stored = uisp.store_token(db, "east", {"token": "synthetic-east-readonly-canary"}, user)
    approval = {"confirm": True, "reference": "SYN-SCOPE-1", "fingerprint": stored["fingerprint"]}
    for named in (None, {"uisp": [["https://west.example.invalid", "192.0.2.12"]]}, {"libreqos": [["https://east.example.invalid", "192.0.2.10"]]}):
        sign(named)
        with pytest.raises(ValueError, match="authorization"):
            uisp.approve(db, "east", approval, user)
    sign(SIGNED)
    assert uisp.approve(db, "east", approval, user)["authorized"]
    with pytest.raises(IntegrationFailure):
        uisp.sync_sources(db)


def test_libreqos_source_follows_the_signed_scope_and_never_collects_offline(offline):
    db, user, sign = offline
    body = ServerInput(name="Shaper", origin="https://shaper.example.invalid", api_key="synthetic-key", enabled=True, approved=True,
                       entitlement_note="Synthetic review")
    with pytest.raises(HTTPException):
        configure_shaper(0, body, db=db, user=user)
    sign(SIGNED)
    row = configure_shaper(0, body, db=db, user=user)
    with pytest.raises(IntegrationFailure):
        health.poll(db, row["id"])
    assert db.get(HealthServer, row["id"]).last_success_at is None


def test_powercode_needs_the_exact_signed_origin_and_address(offline):
    db, user, sign = offline
    values = dict(endpoint="https://powercode.synthetic.invalid:444", address="192.0.2.80", expected_revision=0, emergency_disabled=False,
                  server_timezone="America/New_York")
    body = powercode.NativeConfiguration(**values)
    with pytest.raises(ValueError, match="host read-only activation"):
        powercode.configure(db, user, body)
    sign({"powercode": [["https://powercode.synthetic.invalid:444", "192.0.2.81"]]})
    with pytest.raises(ValueError, match="host read-only activation"):
        powercode.configure(db, user, body)
    sign(SIGNED)
    assert powercode.configure(db, user, body)
    assert not settings.powercode_native_enabled and settings.offline_mode


@pytest.mark.parametrize("value", ["", "{", "[]", "null", '{"uisp": null}', '{"uisp": [["https://east.example.invalid"]]}'])
def test_malformed_scope_text_grants_nothing(monkeypatch, value):
    monkeypatch.setattr(settings, "host_scope_origins", value)
    assert not signed_source("uisp", "https://east.example.invalid")
