"""Host enrollment tool: validates and encrypts, connects to nothing, reveals nothing."""
import io
import json
import socket

import pytest
from cryptography.fernet import Fernet

from app.core.config import settings
from app.integrations.standard_snmp import StandardConfig, credentials
from app.monitoring_enrollment import main

CANARY = "synthetic-canary-secret"
V3 = {"username": "synthetic-reader", "auth_key": CANARY + "-auth", "priv_key": CANARY + "-priv"}


@pytest.fixture
def host(tmp_path, monkeypatch):
    key = tmp_path / "vault.key"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    monkeypatch.setattr(settings, "notifications_vault_key_file", str(key))
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("No connection is allowed"))
    return tmp_path


def config(host, **values):
    path = host / "device.json"
    path.write_text(json.dumps({"device_id": 7, "address": "203.0.113.7", "allowed_addresses": ["203.0.113.7"], "profile": "synthetic.fixture",
        "model": "Synthetic", "firmware": "1.0", "credentials_file": str(host / "sealed.json"), "interfaces": [{"index": 1, "name": "port-1"}]} | values))
    path.chmod(0o600)
    return path


def test_seal_round_trip_is_encrypted_private_and_never_overwritten(host, capsys):
    target = host / "sealed.json"
    assert main(["seal", "--version", "v3", "--output", str(target)], io.StringIO(json.dumps(V3))) == 0
    assert CANARY not in target.read_text() and CANARY not in capsys.readouterr().out
    assert target.stat().st_mode & 0o777 == 0o600
    loaded = credentials(StandardConfig.model_validate_json(config(host).read_text()), settings.notifications_vault_key_file)
    assert loaded.auth_key.get_secret_value() == V3["auth_key"]
    before = target.read_bytes()
    assert main(["seal", "--version", "v3", "--output", str(target)], io.StringIO(json.dumps(V3))) == 1
    assert target.read_bytes() == before


@pytest.mark.parametrize("version,value", [("v3", {"community": CANARY}), ("v2c", V3), ("v3", {**V3, "extra": CANARY}), ("v3", "not an object")])
def test_wrong_credentials_are_refused_without_echo(host, capsys, version, value):
    assert main(["seal", "--version", version, "--output", str(host / "x.json")], io.StringIO(json.dumps(value))) == 1
    out = capsys.readouterr()
    assert CANARY not in out.out + out.err and not (host / "x.json").exists()


def test_check_reports_disabled_defaults_without_an_address(host, capsys, monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", True)
    assert main(["check", "--kind", "snmp", "--config", str(config(host))]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["refused_now"] == "disabled" and not data["host"]["host_kind_enabled"] and data["host"]["offline_mode"]
    assert "203.0.113.7" not in out and "sealed.json" not in out


def test_check_refuses_shared_files_and_unknown_fields(host, capsys):
    path = config(host, set_oid="1.3.6.1")
    assert main(["check", "--kind", "snmp", "--config", str(path)]) == 1
    path = config(host)
    path.chmod(0o644)
    assert main(["check", "--kind", "snmp", "--config", str(path)]) == 1
    assert "203.0.113.7" not in capsys.readouterr().out
