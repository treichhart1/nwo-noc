"""Format 2 host authorization: exact collectors, still refused by default."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.core_readonly_policy import collectors, validate_scope
from test_core_readonly import host_module, scope

SNMP = {"profile": "synthetic-switch", "model": "Synthetic", "firmware": "1.0", "interfaces": [{"index": 1, "name": "uplink"}]}
KEYS = {"username": "noc-reader", "auth_key": "synthetic-auth-key", "priv_key": "synthetic-priv-key"}


def entry(kind="snmp", ident=2, **changes):
    return {"kind": kind, "device_id": ident, "address": f"192.0.2.{ident}", "interval_seconds": 60,
            "credential": None if kind == "reachability" else "tower-switches",
            "config": {} if kind == "reachability" else dict(SNMP)} | changes


def source(provider="powercode", **changes):
    operations = {"powercode": ["synchronize", "tickets"], "libreqos": ["telemetry"], "uisp": ["inventory"]}
    return {"provider": provider, "origin": f"https://{provider}.example.invalid", "address": "192.0.2.40",
            "operations": operations[provider]} | changes


def legacy(ident=5, **changes):
    grant = {"device_id": ident, "address": f"192.0.2.{ident}", "reference": "synthetic exception",
             "reason": "equipment_cannot_support_snmpv3", "acknowledged_cleartext": True,
             "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()} | changes
    return entry(ident=ident, credential=f"old-{ident}", config=SNMP | {"version": "v2c", "legacy_v2c": grant})


def second(enrolled=(), sources=(), approved=False, **changes):
    return scope(format=2, collectors={"enrolled": list(enrolled), "sources": list(sources), "snmpv2c_approved": approved}, **changes)


def check(value):
    return validate_scope(json.dumps(value), commit="a" * 40, tree="b" * 40, machine="c" * 64)


def test_every_collector_type_has_an_exact_signed_boundary():
    value = check(second([entry(), entry("reachability"), entry("reachability", 1), legacy()],
                         [source(), source("libreqos", address="192.0.2.41"), source("uisp", address="192.0.2.42")], True))
    allowed = host_module().scope_addresses(value, {"db": "172.20.0.2", "redis": "172.20.0.3"})
    assert allowed == {"127.0.0.1", "172.20.0.2", "172.20.0.3", "192.0.2.10", "192.0.2.1", "192.0.2.2", "192.0.2.5",
                       "192.0.2.40", "192.0.2.41", "192.0.2.42"}
    assert collectors(scope()) == {"enrolled": [], "sources": [], "snmpv2c_approved": False}


@pytest.mark.parametrize("value", [
    scope(collectors={"enrolled": [], "sources": [], "snmpv2c_approved": False}),           # format 1 is unchanged
    scope(format=2), scope(format=3), scope(format=True), second() | {"extra": 1},
    second([entry(), entry()]), second([entry(kind="telnet")]), second([entry(interval_seconds=59)]),
    second([entry(address="0.0.0.0")]), second([entry(address="192.0.2.0/24")]), second([entry(address="127.0.0.1")]),
    second([entry(address="224.0.0.1")]), second([entry(ident=1, address="192.0.2.9")]),    # device 1 is a router at .1
    second([entry(ident=3, address="192.0.2.1")]),                                         # and .1 belongs to device 1
    second([entry(credential=None)]), second([entry("reachability", credential="tower-switches")]),
    second([entry(config=SNMP | {"address": "192.0.2.200"})]), second([entry(config=SNMP | {"enabled": True})]),
    second([entry(config=SNMP | {"nested": [{"community": "synthetic-clear"}]})]),
    second([legacy()]),                                                                    # needs the scope switch too
    second([entry()], approved=True),                                                      # switch without an exception
    second([entry(config=SNMP | {"version": "v2c"})], approved=True),
    second([entry(config=SNMP | {"version": "v1"})], approved=True),
    second([legacy(address="192.0.2.77")], approved=True), second([legacy(device_id=9)], approved=True),
    second([legacy(expires_at="2099-01-01T00:00:00")], approved=True),
    second([legacy(), entry(credential="old-5")], approved=True),                           # community reused as SNMPv3
    second([legacy(), legacy(6) | {"credential": "old-5"}], approved=True),
    second(sources=[source(origin="http://powercode.example.invalid")]), second(sources=[source(origin="https://powercode.example.invalid/uapi")]),
    second(sources=[source(origin="https://user@powercode.example.invalid")]), second(sources=[source(origin="https://*.example.invalid")]),
    second(sources=[source(origin="https://192.0.2.99")]), second(sources=[source(operations=["synchronize", "delete"])]),
    second(sources=[source(operations=[])]), second(sources=[source() | {"provider": "other"}]),
    second(sources=[source(), source(origin="https://other.example.invalid")]),            # one Powercode source
    second(sources=[source("uisp"), source("uisp", address="192.0.2.43")]),
    second(sources=[source("uisp"), source("libreqos", origin="https://uisp.example.invalid:9123", address="192.0.2.43")]),
    second(sources=[source("uisp", origin="https://192.0.2.10", address="192.0.2.10")]),     # already the first UISP
])
def test_scope_two_fails_closed(value):
    with pytest.raises((ValueError, TypeError, KeyError, AttributeError)):
        check(value)


def test_signed_scope_stays_within_the_approved_device_limit():
    from app.core.config import Settings
    from app.core_readonly_policy import MAX_POLLED_DEVICES
    assert MAX_POLLED_DEVICES == Settings.model_fields["rf_scheduler_max_devices"].default == 500

    def fleet(count):  # Device 1 is the router of the base scope.
        return second([entry("reachability", n, address=f"198.18.{n // 250}.{n % 250 + 1}") for n in range(2, count + 1)])

    check(fleet(500))
    with pytest.raises(ValueError, match="approved to poll"):
        check(fleet(501))


def test_authorization_expires_and_is_bound_to_one_host_and_source():
    value = second([entry()])
    assert check(value)["collectors"]["enrolled"][0]["address"] == "192.0.2.2"
    for change in ({"expires_at": "2020-01-01T00:00:00+00:00"}, {"machine": "f" * 64}, {"commit": "f" * 40}, {"tree": "f" * 40},
                   {"expires_at": (datetime.now(timezone.utc) + timedelta(days=8)).isoformat()}):
        with pytest.raises(ValueError):
            check(value | change)


def test_overlay_grants_only_the_worker_and_tells_the_offline_api_what_it_may_save(tmp_path, monkeypatch):
    core = host_module()
    state = {"project": "synthetic", "commit": "a" * 40, "tree": "b" * 40}
    value = check(second([entry("reachability")], [source()]))
    overlay = core.overlay(value, Path("/etc/nwo-noc/core-readonly/runtime"), {"db": "172.20.0.2", "redis": "172.20.0.3"}, state, "f" * 64)
    worker, backend = overlay["services"]["worker"], overlay["services"]["backend"]
    assert worker["sysctls"] == {"net.ipv4.ping_group_range": "10001 10001"} and "cap_add" not in worker
    assert worker["extra_hosts"]["powercode.example.invalid"] == "192.0.2.40"
    assert set(backend) == {"environment"} and set(backend["environment"]) == {"HOST_SCOPE_ORIGINS"}
    assert json.loads(backend["environment"]["HOST_SCOPE_ORIGINS"])["powercode"] == [["https://powercode.example.invalid", "192.0.2.40"]]
    # A format 1 authorization produces the same composition as before.
    first = core.overlay(check(scope()), Path("/x"), {"db": "172.20.0.2", "redis": "172.20.0.3"}, state, "f" * 64)
    assert set(first["services"]) == {"worker", "planning-worker"} and "sysctls" not in first["services"]["worker"]
    for service, body, valid in (("backend", backend, True), ("backend", {"environment": {"OFFLINE_MODE": "false"}}, False),
                                 ("backend", backend | {"networks": ["core-egress"]}, False), ("frontend", {}, False)):
        host = type("Host", (), {"lib": tmp_path})
        monkeypatch.setattr(core, "active", lambda _: True)
        changed = {**overlay, "services": {**overlay["services"], service: body}}
        monkeypatch.setattr(core, "private_file", lambda p, **_: b"core-readonly-pilot\n" if str(p).endswith("active") else json.dumps(changed).encode())
        if valid: assert core.composition(host)
        else:
            with pytest.raises(core.Reject): core.composition(host)


def bootstrap(tmp_path, value, secrets, code):
    from cryptography.fernet import Fernet
    root = tmp_path / "scope"; root.mkdir(mode=0o700)
    key = tmp_path / "vault"; key.write_bytes(Fernet.generate_key()); key.chmod(0o600)
    for name, data in (("credentials.enc", Fernet(key.read_bytes()).encrypt(json.dumps(secrets).encode())), ("ca.pem", b"synthetic")):
        (root / name).write_bytes(data); (root / name).chmod(0o600)
    temporary = tmp_path / "tmpfs"; temporary.mkdir(mode=0o700)
    prefix = '''import json,sys,os
from pathlib import Path
from app import core_readonly_worker as w
real,key=w.private,Path(sys.argv[2])
w.private=lambda p,maximum=131072:real(key if str(p)=='/run/nwo-noc-keys/notifications' else p,maximum)
w.Path=lambda p:key if str(p)=='/run/nwo-noc-keys/notifications' else Path(p)
s=w.configure(Path(sys.argv[1]),Path(sys.argv[3]),json.loads(sys.argv[4]))
'''
    env = {**os.environ, "APP_ENV": "staging", "OFFLINE_MODE": "true", "CUSTOMER_PII_ENCRYPTION_ENABLED": "true",
           "DATABASE_URL": "sqlite://", "SECRET_KEY": "synthetic-bootstrap-secret-key-at-least-32-chars",
           "ADMIN_PASSWORD": "synthetic-bootstrap-only-password"}
    return subprocess.run([sys.executable, "-c", prefix + code, str(root), str(key), str(temporary), json.dumps(value)],
                          env=env, capture_output=True, timeout=60, text=True)


ROUTER = {"1": {"username": "fixture-reader", "password": "synthetic-secret-canary"}}


def test_worker_enables_only_the_signed_collectors_with_private_files(tmp_path):
    value = second([entry(), entry("reachability"), legacy()],
                   [source(), source("libreqos", address="192.0.2.41"), source("uisp", address="192.0.2.42")], True)
    result = bootstrap(tmp_path, value, {"mikrotik": ROUTER, "uisp_token": "synthetic-uisp-canary",
        "snmp": {"tower-switches": KEYS, "old-5": {"community": "synthetic-community-canary"}}}, '''
from app.core.config import settings
from app.radio_poll import private_json
from app.integrations.standard_snmp import StandardConfig, credentials
from app.integrations.icmp_reachability import ReachabilityConfig
assert s is settings and not settings.offline_mode
assert settings.snmp_standard_enabled and settings.reachability_icmp_enabled and settings.snmp_legacy_v2c_approved
assert not settings.rf_snmp_enabled and not settings.rf_microwave_enabled
assert settings.powercode_native_enabled and settings.powercode_allowed_addresses=='192.0.2.40'
assert settings.libreqos_enabled and settings.libreqos_allowed_origins=='https://libreqos.example.invalid'
assert settings.uisp_servers_enabled and settings.uisp_allowed_origins=='https://192.0.2.10,https://uisp.example.invalid'
assert not settings.pushover_native_worker_enabled and not settings.sms_native_worker_enabled
manifest=private_json(settings.rf_scheduler_manifest_file)
assert {(m['kind'],m['device_id']) for m in manifest}=={('snmp',2),('reachability',2),('snmp',5)}
for m in manifest:
    c=(StandardConfig if m['kind']=='snmp' else ReachabilityConfig).model_validate(private_json(m['config_file']))
    c.validate_connection()
    assert c.allowed_addresses==(c.address,)
    if m['kind']=='snmp': assert credentials(c,settings.notifications_vault_key_file)
everything=json.dumps(dict(os.environ))+repr(settings)+''.join(p.read_text() for p in Path(sys.argv[3]).iterdir() if p.name.startswith(('snmp','reach','manifest')))
assert not any(v in everything for v in ('synthetic-auth-key','synthetic-priv-key','synthetic-community-canary','synthetic-secret-canary'))
print('validated')
''')
    assert result.returncode == 0 and result.stdout.strip() == "validated", result.stderr


@pytest.mark.parametrize("snmp", [{}, {"tower-switches": KEYS, "unapproved": KEYS}, {"tower-switches": KEYS | {"priv_key": "short"}}])
def test_credentials_must_match_the_signed_names_exactly(tmp_path, snmp):
    result = bootstrap(tmp_path, second([entry()]), {"mikrotik": ROUTER, "uisp_token": "synthetic", "snmp": snmp}, "print('started')")
    assert result.returncode != 0 and "started" not in result.stdout


def test_format_one_leaves_every_added_collector_off(tmp_path):
    result = bootstrap(tmp_path, scope(), {"mikrotik": ROUTER, "uisp_token": "synthetic-uisp"}, '''
assert not any((s.snmp_standard_enabled,s.reachability_icmp_enabled,s.rf_snmp_enabled,s.rf_microwave_enabled,s.snmp_legacy_v2c_enabled,
 s.powercode_native_enabled,s.libreqos_enabled,s.uisp_servers_enabled,s.rf_scheduler_manifest_file))
assert w.source_tasks(None,json.loads(sys.argv[4]))==[]
print('off')''')
    assert result.returncode == 0 and "off" in result.stdout, result.stderr


def test_enrollment_documents_use_the_collectors_own_models():
    from app.core_readonly_worker import check as offline_check, enrolled_document
    mapping = {"profile": "airmax-ac-mib-v1", "mib_sha256": "a" * 64, "fields": {"rssi_dbm": {"oid": "1.3.6.1.4.1.99999.1", "unit": "dbm"}}}
    radio = entry("radio", config={"mapping": mapping, "policy": {"mapping_validated": True}})
    document = enrolled_document(radio, "/private")
    assert document["policy"]["allowed_addresses"] == ["192.0.2.2"] and document["policy"]["enabled"]
    offline_check(json.dumps({"enrolled": [entry(), entry("reachability"), radio]}))
    for bad in (entry(config={}), entry(config=SNMP | {"oid": "1.3.6.1"}), entry("reachability", config={"count": 500}),
                entry("radio", config={"mapping": mapping, "policy": {"address": "192.0.2.9"}}),
                entry(config=SNMP | {"min_interval_seconds": 300})):
        with pytest.raises(ValueError):
            offline_check(json.dumps({"enrolled": [bad]}))


def test_each_source_keeps_its_own_cadence_and_never_overlaps(monkeypatch):
    from threading import Event
    from app.core_readonly_worker import SourceTask
    started, release, calls = Event(), Event(), []
    def slow(): started.set(); release.wait(5)
    with ThreadPoolExecutor(2) as pool:
        first, second_task = SourceTask(pool, "powercode", slow, 60), SourceTask(pool, "libreqos", lambda: calls.append(1), 60)
        first.tick(0); second_task.tick(0); assert started.wait(5)
        first.tick(1000); second_task.pending.result(5); second_task.tick(59); second_task.tick(60); second_task.pending.result(5)
        assert calls == [1, 1]
        release.set()


def test_powercode_reads_stay_inside_the_signed_operations(monkeypatch):
    from types import SimpleNamespace
    import app.customers.powercode_poll as poll
    import app.customers.powercode_routes as routes
    monkeypatch.setattr(poll, "settings", SimpleNamespace(powercode_native_enabled=True, offline_mode=False, integrations_admin_approved=True))
    connection = SimpleNamespace(emergency_disabled=False, native_state={}, native_options={}, updated_by=1, source_key="synthetic")
    actor = SimpleNamespace(role="admin", is_active=True)
    db = SimpleNamespace(get=lambda model, _: connection if model is poll.PowercodeConnection else actor, scalar=lambda _: "7")
    asked = []
    monkeypatch.setattr(routes, "native_operation", lambda _db, _actor, operation, *_: asked.append(operation) or {"status": operation})
    for operations in (None, {"tickets"}, {"customer_equipment"}, frozenset()):
        poll.cycle(db, operations=operations)
    assert asked == ["synchronize", "tickets", "customer_equipment"]


def test_offline_api_may_save_only_a_signed_source(monkeypatch):
    import app.core.host_scope as host_scope
    from types import SimpleNamespace
    named = json.dumps({"powercode": [["https://powercode.example.invalid", "192.0.2.40"]], "uisp": [], "libreqos": []})
    monkeypatch.setattr(host_scope, "settings", SimpleNamespace(host_scope_origins=named))
    assert host_scope.signed_source("powercode") and not host_scope.signed_source("uisp")
    assert host_scope.signed_source("powercode", "https://powercode.example.invalid/", "192.0.2.40")
    assert not host_scope.signed_source("powercode", "https://powercode.example.invalid", "192.0.2.41")
    assert not host_scope.signed_source("powercode", "http://powercode.example.invalid")
    for value in ("", "{", "[]", '{"powercode":[1]}'):
        monkeypatch.setattr(host_scope, "settings", SimpleNamespace(host_scope_origins=value))
        assert not host_scope.signed_source("powercode", "https://powercode.example.invalid")


def test_every_snmp_and_radio_request_rechecks_the_authorization(monkeypatch):
    import asyncio
    import app.core_readonly_worker as worker
    from app.integrations.radio_snmp import MIBMapping, RadioCollector, SNMPPolicy
    from app.integrations.read_only import IntegrationFailure
    asked = []
    class Transport:
        async def get(self, *_): asked.append(1); return {}
    monkeypatch.setenv("CORE_SOURCE_COMMIT", "a" * 40)
    monkeypatch.setattr(worker, "scope_at", lambda _: (_ for _ in ()).throw(ValueError("revoked")))
    mapping = MIBMapping(profile="airmax-ac-mib-v1", mib_sha256="a" * 64, fields={"rssi_dbm": {"oid": "1.3.6.1.4.1.99999.1", "unit": "dbm"}})
    policy = SNMPPolicy(enabled=True, admin_approved=True, mapping_validated=True, address="192.0.2.2", allowed_addresses=("192.0.2.2",))
    with pytest.raises(IntegrationFailure, match="disabled"):
        asyncio.run(RadioCollector(mapping, policy, transport=Transport()).collect(None))
    assert asked == []
