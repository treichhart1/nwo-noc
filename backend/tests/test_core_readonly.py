"""Synthetic authority, encrypted credentials and existing canonical scheduler."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core_readonly_policy import validate_scope
from app.integrations.mikrotik_registry import NativeRegistry, registry_config
from app.integrations.read_only import IntegrationFailure
from test_rf_postgres_integration import postgres_db


def scope(**changes):
    return {"format": 1, "purpose": "core-readonly-pilot", "environment": "controlled-fixture", "commit": "a" * 40,
            "tree": "b" * 40, "machine": "c" * 64,
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
            "approval_reference": "synthetic scoped fixture", "poll_interval_seconds": 60,
            "devices": [{"device_id": 1, "address": "192.0.2.1", "collect_ospf": True, "advanced_router": True}],
            "uisp_origin": "https://192.0.2.10", "uisp_address": "192.0.2.10", "ca_sha256": "d" * 64,
            "credentials_sha256": "e" * 64} | changes


def check(value):
    return validate_scope(json.dumps(value), commit="a" * 40, tree="b" * 40, machine="c" * 64)


@pytest.mark.parametrize("change", [
    {"purpose": "release"}, {"commit": "f" * 40}, {"tree": "f" * 40}, {"machine": "f" * 64},
    {"expires_at": "2020-01-01T00:00:00+00:00"}, {"expires_at": "2099-01-01T00:00:00+00:00"},
    {"expires_at": "2099-01-01"}, {"uisp_origin": "http://192.0.2.10"},
    {"uisp_origin": "https://192.0.2.10:8080"}, {"uisp_origin": "https://user:pass@192.0.2.10"},
    {"uisp_origin": "https://192.0.2.10/redirect"}, {"uisp_origin": "https://uisp.invalid", "uisp_address": "127.0.0.1"},
    {"uisp_origin": "https://127.0.0.11"}, {"uisp_origin": "https://169.254.169.254"},
    {"devices": [], "uisp_origin": "", "uisp_address": ""}, {"arbitrary_networks": ["0.0.0.0/0"]},
])
def test_scope_fails_closed(change):
    with pytest.raises((ValueError, TypeError)):
        check(scope(**change))


def native(device_id=1, **changes):
    return {"device_id": device_id, "enabled": True, "admin_approved": True,
            "address": f"192.0.2.{device_id}", "allowed_addresses": [f"192.0.2.{device_id}"],
            "ca_file": "/synthetic/ca.pem", "credentials_file": f"/synthetic/{device_id}.json"} | changes


def test_forty_two_device_registry_is_bounded_unique_and_not_cached(tmp_path):
    path = tmp_path / "fleet.json"
    data = {"format": 1, "devices": [native(i) for i in range(1, 43)]}
    path.write_text(json.dumps(data)); path.chmod(0o600)
    assert len(NativeRegistry.model_validate(data).devices) == 42
    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(lambda i: registry_config(path, i), range(1, 43)))
    assert {v.device_id for v in values} == set(range(1, 43))
    data["devices"] = data["devices"][:1]
    path.write_text(json.dumps(data))
    with pytest.raises(IntegrationFailure, match="endpoint_denied"):
        registry_config(path, 2)
    path.chmod(0o644)
    with pytest.raises(IntegrationFailure, match="configuration_invalid"):
        registry_config(path, 1)


@pytest.mark.parametrize("devices", [
    [native(), native()], [native(), native(2, address="192.0.2.1", allowed_addresses=["192.0.2.1"])],
    [native(allowed_addresses=["192.0.2.1", "192.0.2.2"])], [native(enabled=False)],
    [native(address="127.0.0.1", allowed_addresses=["127.0.0.1"])], [], [native()] * 257,
])
def test_fleet_rejects_ambiguous_or_unsafe_enrollment(devices):
    with pytest.raises((ValidationError, IntegrationFailure)):
        NativeRegistry.model_validate({"format": 1, "devices": devices})


def test_fleet_settings_preserve_offline_and_single_mode_guards():
    from app.core.config import Settings
    values = {"secret_key": "synthetic-settings-key-at-least-32-characters", "admin_password": "synthetic-only-password",
              "database_url": "sqlite://", "offline_mode": False, "app_env": "staging",
              "integrations_admin_approved": True, "mikrotik_enabled": True, "rf_scheduler_enabled": True,
              "mikrotik_native_registry_file": "/synthetic/fleet.json"}
    assert Settings(**values).mikrotik_device_id is None
    for change in ({"offline_mode": True}, {"rf_scheduler_enabled": False},
                   {"integrations_admin_approved": False}, {"mikrotik_device_id": 1},
                   {"mikrotik_native_config_file": "/synthetic/single.json"}, {"mikrotik_password": "mixed"}):
        with pytest.raises(ValidationError): Settings(**(values | change))


def test_fleet_enrolls_canonical_jobs_and_denies_wrong_inventory(postgres_db, monkeypatch, tmp_path):
    from sqlalchemy import select
    from app.core.config import settings
    from app.models.entities import Device, MonitoringJob
    from app.services.monitoring_scheduler import configured, claim
    from app.services.monitoring_collectors import collect
    from app.integrations.mikrotik_native import NativeClient, normalize_native
    from test_mikrotik_native import payload
    db = postgres_db
    devices = [Device(name=f"Synthetic tower{i}", source="synthetic", external_id=f"core-{i}",
                      vendor="MikroTik", ip_address=f"192.0.2.{i}", enabled=True, authorized=True) for i in (1, 2)]
    db.add_all(devices); db.flush()
    configs = []
    for i, device in enumerate(devices, 1):
        cred = tmp_path / f"{i}.json"; cred.write_text(json.dumps({"username": f"fixture-{i}", "password": f"synthetic-secret-{i}"})); cred.chmod(0o600)
        configs.append(native(device.id, address=device.ip_address, allowed_addresses=[device.ip_address], credentials_file=str(cred)))
    path = tmp_path / "fleet.json"; path.write_text(json.dumps({"format": 1, "devices": configs})); path.chmod(0o600)
    for k, v in {"offline_mode": False, "integrations_admin_approved": True, "mikrotik_enabled": True,
                 "rf_scheduler_enabled": True, "mikrotik_device_id": None, "mikrotik_native_config_file": "",
                 "mikrotik_native_registry_file": str(path)}.items(): monkeypatch.setattr(settings, k, v)
    configured(db)
    rows = list(db.scalars(select(MonitoringJob).where(MonitoringJob.device_id.in_([d.id for d in devices]))))
    assert len(rows) == 2 and all(r.timeout_seconds == 40 for r in rows)
    seen = []
    def fixture(client):
        seen.append((client.config.device_id, client.credentials.username.get_secret_value()))
        return normalize_native(payload("6.49.18" if client.config.device_id == devices[0].id else "7.20.2"))
    monkeypatch.setattr(NativeClient, "collect", fixture)
    for row in rows: assert collect(db, row, datetime.now(timezone.utc)).payload["cpu_percent"] == 23
    assert len(set(seen)) == 2
    first = claim(db, "core-worker-A", limit=8)
    assert len(first) == 2 and claim(db, "core-worker-B", limit=8) == []
    devices[0].ip_address = "192.0.2.99"
    with pytest.raises(IntegrationFailure, match="endpoint_denied"):
        collect(db, rows[0], datetime.now(timezone.utc))
    assert len(seen) == 2


def host_module():
    root = Path(__file__).resolve().parents[2]
    import sys
    monkey = pytest.MonkeyPatch(); monkey.syspath_prepend(str(root / "scripts/host"))
    spec = importlib.util.spec_from_file_location("core_host_fixture", root / "scripts/host/core_monitoring.py")
    value = importlib.util.module_from_spec(spec); spec.loader.exec_module(value)
    monkey.undo()
    return value


def test_actual_docker_host_none_networks_have_no_ipam_subnets():
    root=Path(__file__).resolve().parents[2]
    spec=importlib.util.spec_from_file_location('core_acceptance_fixture',root/'tests/installer/core_acceptance.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    values=module.occupied_subnets([{'Name':'host','IPAM':{'Config':None}},
        {'Name':'none','IPAM':None},{'Name':'empty'},
        {'Name':'bridge','IPAM':{'Config':[{'Subnet':'172.25.0.0/16'},{'Subnet':'fd00::/64'},{'Gateway':'172.25.0.1'}]}}])
    assert [str(v) for v in values]==['172.25.0.0/16','fd00::/64']


def test_fixture_resource_diagnostics_never_export_configuration_or_raw_health_logs():
    root=Path(__file__).resolve().parents[2]
    spec=importlib.util.spec_from_file_location('core_acceptance_resources',root/'tests/installer/core_acceptance.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    value=module.fixture_status({'State':{'Status':'exited','Running':False,'OOMKilled':True,'ExitCode':137,
        'Health':{'Status':'unhealthy','Log':['synthetic-private-health-output']}},
        'Config':{'Env':['TOKEN=synthetic-secret']},'RestartCount':2,'HostConfig':{'Memory':134217728}})
    assert value['oom_killed'] and value['restart_count']==2 and value['memory_limit_bytes']==134217728
    assert 'synthetic' not in json.dumps(value) and 'Config' not in value


def test_overlay_only_grants_egress_to_worker_and_mounts_ciphertext():
    module = host_module()
    value = module.overlay(scope(), Path("/private/scope"), {"db": "172.30.0.2", "redis": "172.30.0.3"}, {"commit": "a" * 40, "tree": "b" * 40, "project": "fixture"}, "f" * 64)
    assert set(value["services"]) == {"worker", "planning-worker"}
    assert value["services"]["planning-worker"] == {"restart": "no"}
    worker = value["services"]["worker"]
    assert worker["cgroup_parent"] == "nwo-noc-core.slice" and worker["restart"] == "no"
    assert "password" not in json.dumps(value).lower()
    assert set(worker["environment"]) == {"CORE_SOURCE_COMMIT", "CORE_SOURCE_TREE", "CORE_AUTHORIZATION_SHA256"}
    assert worker["command"] == ["python", "-m", "app.core_readonly_worker"]
    text = module.slice_content()
    assert "IPAddressDeny=any" in text and "IPAddressAllow=" not in text
    assert "0.0.0.0/0" not in text and "127.0.0.11" not in text


def test_profile_tools_cannot_follow_an_ambient_remote_docker_context(monkeypatch):
    module=host_module(); observed=[]
    monkeypatch.setenv('DOCKER_HOST','tcp://unapproved.invalid:2375')
    monkeypatch.setenv('DOCKER_CONTEXT','unapproved')
    monkeypatch.setattr(module.subprocess,'run',lambda argv,**kw: observed.append((argv,kw)) or SimpleNamespace(returncode=0,stdout=b'',stderr=b''))
    module.command(['docker','info'])
    argv,kw=observed[0]
    assert argv==['/usr/bin/docker','--host=unix:///var/run/docker.sock','info']
    assert 'DOCKER_HOST' not in kw['env'] and 'DOCKER_CONTEXT' not in kw['env']
    assert not kw.get('shell',False)


def test_invalid_scope_is_checked_at_transport_boundary(monkeypatch):
    from app.core_readonly_worker import transport_guard
    monkeypatch.setenv("CORE_SOURCE_COMMIT", "synthetic-invalid-scope")
    with pytest.raises(IntegrationFailure, match="disabled"): transport_guard()


def test_native_authority_is_rechecked_per_command_not_per_protocol_byte(monkeypatch):
    import app.core_readonly_worker as worker
    from app.integrations.mikrotik_native import encode_sentence, READ_SENTENCES
    from test_mikrotik_native import ready, Stream
    checks=[]; monkeypatch.setattr(worker,'transport_guard',lambda:checks.append(True))
    stream=Stream(encode_sentence(['!re','=name=synthetic'])+encode_sentence(['!done']))
    client=ready(stream)
    assert client._exchange(next(iter(READ_SENTENCES)))==[{'name':'synthetic'}]
    assert checks==[True]  # Many fragmented recv calls, one newly authorized read.


def test_actual_worker_bootstrap_does_not_bind_offline_settings_or_leak_credentials(tmp_path):
    import os
    import subprocess
    import sys
    from cryptography.fernet import Fernet
    root = tmp_path / "scope"; root.mkdir(mode=0o700)
    key = tmp_path / "vault"; key.write_bytes(Fernet.generate_key()); key.chmod(0o600)
    encrypted = Fernet(key.read_bytes()).encrypt(json.dumps({"mikrotik": {"1": {"username": "fixture-reader", "password": "synthetic-secret-canary"}}, "uisp_token": "synthetic-uisp-canary"}).encode())
    (root / "credentials.enc").write_bytes(encrypted); (root / "credentials.enc").chmod(0o600)
    (root / "ca.pem").write_text("synthetic-no-transport"); (root / "ca.pem").chmod(0o600)
    temporary = tmp_path / "tmpfs"; temporary.mkdir(mode=0o700)
    code = '''import json,sys,os
from pathlib import Path
from app import core_readonly_worker as w
real=w.private
w.private=lambda p,maximum=131072:real(Path(sys.argv[2]) if str(p)=='/run/nwo-noc-keys/notifications' else p,maximum)
s=w.configure(Path(sys.argv[1]),Path(sys.argv[3]),json.loads(sys.argv[4]))
from app.core.config import settings
from app.services import monitoring_scheduler as scheduler
from app.integrations import mikrotik
assert scheduler.settings is settings and mikrotik.settings is settings and s is settings
assert not settings.offline_mode and settings.rf_scheduler_enabled
assert not settings.notifications_worker_enabled and not settings.sms_native_transport_enabled
assert not settings.email_native_transport_enabled and not settings.planning_worker_enabled
assert not settings.powercode_live_enabled and not settings.ipam_discovery_enabled
assert not settings.powercode_native_enabled and settings.customer_pii_encryption_enabled
assert settings.uisp_token.get_secret_value()=='synthetic-uisp-canary'
assert 'synthetic-secret-canary' not in repr(settings)
assert 'synthetic-uisp-canary' not in repr(settings)
assert 'synthetic-uisp-canary' not in json.dumps(dict(os.environ))
print(json.dumps({'validated':True,'singleton_correct':True,'plaintext_environment':False}))
'''
    env = {**os.environ, "APP_ENV": "staging", "OFFLINE_MODE": "true",
           "CUSTOMER_PII_ENCRYPTION_ENABLED":"true",
           "DATABASE_URL": "sqlite://", "SECRET_KEY": "synthetic-bootstrap-secret-key-at-least-32-chars",
           "ADMIN_PASSWORD": "synthetic-bootstrap-only-password"}
    result = subprocess.run([sys.executable, "-c", code, str(root), str(key), str(temporary), json.dumps(scope())],
                            env=env, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode()
    assert json.loads(result.stdout)["singleton_correct"]


def test_recorded_processors_keep_configured_intervals_no_overlap_and_failure_isolation():
    from app.core_readonly_worker import RecordedHealthTasks
    from threading import Event
    entered, release = Event(), Event()
    calls = []
    def tower():
        calls.append('tower')
        if len(calls)==1:
            entered.set()
            assert release.wait(5)
            raise ValueError('synthetic malformed observation')
    def detector(): calls.append('detector')
    with ThreadPoolExecutor(max_workers=1) as pool:
        tasks=RecordedHealthTasks(pool,tower=tower,detector=detector,tower_interval=15,detector_interval=30)
        try:
            tasks.tick(0); assert entered.wait(5)
            first=tasks.pending
            tasks.tick(15)
            assert tasks.pending is first and calls==['tower']
        finally: release.set()
        assert first.result(5)=={'tower':'retry','detector':'complete'}
        tasks.tick(15);assert tasks.pending.result(5)=={'tower':'complete'}
        tasks.tick(29);assert tasks.pending is None
        tasks.tick(30);assert tasks.pending.result(5)=={'tower':'complete','detector':'complete'}
        assert calls==['tower','detector','tower','tower','detector']


def test_uisp_stored_unit_bearing_evidence_uses_existing_hysteresis(postgres_db):
    from sqlalchemy import select
    from app.models.entities import Device, MonitoringAlert
    from app.integrations.uisp_rf_collection import stage_uisp_rf_batch
    db = postgres_db
    d = Device(source="uisp", external_id="core-uisp-alert", name="Synthetic degraded radio", enabled=True)
    db.add(d); db.flush()
    at = datetime.now(timezone.utc)
    raw = [{"identification": {"id": d.external_id}, "radio": {"rssi_dbm": -85, "snr_db": 12}}]
    for age in (122, 61, 0):
        result = stage_uisp_rf_batch(db, raw, sampled_at=at-timedelta(seconds=age), min_interval_seconds=60, evaluate_alerts=True)
        assert result["staged"] == 1
    alerts = list(db.scalars(select(MonitoringAlert).where(MonitoringAlert.device_id == d.id, MonitoringAlert.state == "active")))
    assert {r.rule for r in alerts} >= {"low_signal", "low_snr"}
    assert all(r.category == "rf" for r in alerts)


def test_uisp_vectors_do_not_invent_airtime_traffic_or_availability():
    from app.services.monitoring_alerts import vectors
    row = SimpleNamespace(id=1, sampled_at=datetime.now(timezone.utc), raw_data={"rf_metrics_v1": {"rssi_dbm": -85, "snr_db": 12, "signal": -10, "airtime": 99}})
    result = vectors(row)
    assert len(result) == 1 and result[0]["metrics"]["signal"] == -85
    assert result[0]["radio_status"] is None
    assert "utilization" not in result[0]["metrics"] and "airtime" not in result[0]["metrics"]


def test_signed_scope_rejects_modified_inputs_and_wrong_authority(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    import app.core_readonly_worker as worker
    from app.core_readonly_policy import digest
    machine = tmp_path / "machine"; machine.write_text("synthetic-host-identity\n")
    root = tmp_path / "scope"; root.mkdir(mode=0o700)
    for name, data in (("ca.pem", b"synthetic-ca"), ("credentials.enc", b"encrypted-fixture-input")):
        (root / name).write_bytes(data); (root / name).chmod(0o600)
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    value = scope(machine=digest(machine.read_bytes().strip()), ca_sha256=digest(b"synthetic-ca"), credentials_sha256=digest(b"encrypted-fixture-input"))
    raw = json.dumps(value).encode()
    for name, data in (("authorization.json", raw), ("authorization.sig", key.sign(raw)), ("authority.pem", public)):
        (root / name).write_bytes(data); (root / name).chmod(0o600)
    real = Path
    monkeypatch.setattr(worker, "Path", lambda p: machine if str(p) == "/run/nwo-noc-machine-id" else real(p))
    monkeypatch.setenv("CORE_SOURCE_COMMIT", "a" * 40); monkeypatch.setenv("CORE_SOURCE_TREE", "b" * 40)
    monkeypatch.setenv("CORE_AUTHORIZATION_SHA256", digest(raw))
    assert worker.scope_at(root)["environment"] == "controlled-fixture"
    (root / "credentials.enc").write_bytes(b"tampered")
    with pytest.raises(ValueError): worker.scope_at(root)
    (root / "credentials.enc").write_bytes(b"encrypted-fixture-input")
    other = Ed25519PrivateKey.generate()
    (root / "authorization.sig").write_bytes(other.sign(raw))
    from cryptography.exceptions import InvalidSignature
    with pytest.raises(InvalidSignature): worker.scope_at(root)
    (root / "authorization.sig").write_bytes(key.sign(raw)); (root / "authority.pem").chmod(0o644)
    with pytest.raises(ValueError): worker.scope_at(root)


def test_boot_scope_failure_returns_to_offline_without_deleting_data(tmp_path, monkeypatch):
    module = host_module()
    marker = tmp_path / "core-readonly.active"; marker.write_text("core-readonly-pilot\n")
    sentinel = tmp_path / "preserved-history"; sentinel.write_text("retained")
    calls = []
    host = SimpleNamespace(lib=tmp_path, compose=lambda *args: calls.append(args), event=lambda *a, **kw: calls.append(a))
    def expired(*_): raise ValueError("expired")
    monkeypatch.setattr(module, "refresh_internal", expired)
    module.boot_guard(host, Path("/synthetic/release"), {})
    assert not marker.exists() and sentinel.read_text() == "retained"
    assert calls[0][-2:] == ("stop", "worker")


def test_private_ip_rebinding_preserves_signed_management_scope_and_stops_before_change(tmp_path, monkeypatch):
    module = host_module(); calls = []; writes = {}
    host = SimpleNamespace(etc=tmp_path/'etc',lib=tmp_path/'lib', compose=lambda *a: calls.append(('compose', a)),
                           event=lambda *a, **kw: calls.append(('event', a, kw)))
    value = scope(); old = {'db':'172.25.0.2','redis':'172.25.0.3'}
    current = {'db':'172.25.0.3','redis':'172.25.0.2'}
    monkeypatch.setattr(module, 'scope_configuration', lambda *_:(value,old))
    monkeypatch.setattr(module, 'current_internal', lambda *_:current)
    monkeypatch.setattr(module, 'source_state', lambda s,r:s)
    monkeypatch.setattr(module, 'private_file', lambda *a,**kw:b'unchanged signed bytes')
    monkeypatch.setattr(module, 'write', lambda path,data: (calls.append(('write',str(path))),writes.update({str(path):data})))
    monkeypatch.setattr(module, 'command', lambda argv,**kw:calls.append(('command',argv)))
    monkeypatch.setattr(module, 'validate_active', lambda *_:calls.append(('validated',)))
    state={'commit':'a'*40,'tree':'b'*40,'project':'fixture'}
    module.refresh_internal(host,Path('/synthetic/release'),state)
    assert calls[0][0]=='compose' and calls[0][1][-2:]==('stop','worker')
    permitted=module.scope_addresses(value,current)
    assert permitted=={'172.25.0.2','172.25.0.3','192.0.2.1','192.0.2.10','127.0.0.1'}
    changed=json.loads(writes[str(host.lib/'core-readonly/compose.json')])
    assert changed['services']['worker']['extra_hosts']==current
    assert not any('authorization' in path or 'credentials' in path for path in writes)
    assert all(Path(path).is_relative_to(host.lib) for path in writes)
    assert not any(c[0]=='command' for c in calls)
    assert calls[-1][2]['management_scope_changed'] is False


@pytest.mark.parametrize('invalid',[None,'extra_allow','missing_deny'])
def test_runtime_kernel_policy_is_exact_and_never_writes_protected_etc(monkeypatch,invalid):
    module=host_module();calls=[]
    def command(argv,**kw):
        calls.append(argv)
        if 'show' in argv:
            allowed='127.0.0.1/32 192.0.2.1/32'
            if invalid=='extra_allow':allowed+=' 192.0.2.2/32'
            value=allowed if '--property=IPAddressAllow' in argv else ('' if invalid=='missing_deny' else '0.0.0.0/0 ::/0')
            return SimpleNamespace(stdout=value.encode())
        return SimpleNamespace(stdout=b'')
    monkeypatch.setattr(module,'command',command)
    monkeypatch.setattr(module,'write',lambda *_:pytest.fail('runtime policy must not write protected /etc'))
    from policy import Reject
    if invalid:
        with pytest.raises(Reject):module.apply_kernel_scope({'127.0.0.1','192.0.2.1'})
    else:module.apply_kernel_scope({'127.0.0.1','192.0.2.1'})
    properties=[c for c in calls if 'set-property' in c]
    assert properties[0][-2:]==['IPAddressAllow=','IPAddressDeny=any']
    assert properties[1][-1]=='IPAddressAllow=127.0.0.1/32 192.0.2.1/32'
    assert all('--runtime' in c and c[3]=='nwo-noc-core.slice' for c in properties)


@pytest.mark.parametrize('bad', [None,'image','network','project','missing','stopped'])
def test_private_rebinding_rejects_foreign_or_unverified_services(monkeypatch,bad):
    module=host_module()
    host=SimpleNamespace(compose=lambda *a:SimpleNamespace(stdout=b'db-id redis-id'))
    services=[{'Config':{'Labels':{'com.docker.compose.service':name,'com.docker.compose.project':'fixture'}},
               'Image':'sha256:'+name,'State':{'Running':True},
               'NetworkSettings':{'Networks':{'fixture_isolated':{'IPAddress':'172.25.0.'+str(i)}}}}
              for i,name in enumerate(('db','redis'),2)]
    if bad=='image':services[0]['Image']='sha256:unapproved'
    if bad=='network':services[0]['NetworkSettings']['Networks']={'foreign':{'IPAddress':'192.0.2.200'}}
    if bad=='project':services[0]['Config']['Labels']['com.docker.compose.project']='foreign'
    if bad=='missing':services=services[:1]
    if bad=='stopped':services[0]['State']['Running']=False
    monkeypatch.setattr(module,'private_file',lambda *_:json.dumps({'approval':{'images':{'postgres':'db-image','redis':'redis-image'}}}).encode())
    def command(argv,**kw):
        if argv[1]=='inspect': data=services
        elif argv[1]=='network':data=[{'Internal':True,'Labels':{'com.docker.compose.project':'fixture'}}]
        else:data=[{'Id':'sha256:'+('db' if argv[-1]=='db-image' else 'redis')}]
        return SimpleNamespace(stdout=json.dumps(data).encode())
    monkeypatch.setattr(module,'command',command)
    from app.core_readonly_policy import management_address
    monkeypatch.setattr(module,'policy',lambda *_:SimpleNamespace(management_address=management_address))
    from policy import Reject
    if bad:
        with pytest.raises(Reject):module.current_internal(host,Path('/synthetic/release'),{'project':'fixture'})
    else:
        assert module.current_internal(host,Path('/synthetic/release'),{'project':'fixture'})=={'db':'172.25.0.2','redis':'172.25.0.3'}


@pytest.mark.parametrize("protected_failure", [False, True])
def test_kernel_probe_failures_always_remove_disposable_canary(monkeypatch, protected_failure):
    module = host_module(); calls = []
    def command(argv, **_):
        calls.append(argv)
        if argv[1] == "inspect":
            return SimpleNamespace(stdout=json.dumps([{"NetworkSettings": {"Networks": {"internal": {"IPAddress": "172.25.0.9"}}}}]).encode())
        if "--rm" in argv:
            compile(argv[-1], "probe", "exec")
            protected = any(s.startswith("--cgroup-parent=") for s in argv)
            if protected and protected_failure: raise ValueError("synthetic interrupted probe")
            return SimpleNamespace(stdout=json.dumps({"denied": protected, "allowed": True, "dns_denied": protected}).encode())
        if "-d" in argv: compile(argv[-1], "canary", "exec")
        return SimpleNamespace(stdout=b"")
    monkeypatch.setattr(module, "command", command)
    if protected_failure:
        with pytest.raises(ValueError): module.enforce_probe("sha256:fixture", "nwo-noc-core.slice", "internal", "172.25.0.2")
    else:
        assert module.enforce_probe("sha256:fixture", "nwo-noc-core.slice", "internal", "172.25.0.2")["docker_dns_relay_denied"]
    assert calls[-1][1:3] == ["rm", "-f"]


@pytest.mark.parametrize('stage',['start','inspect'])
def test_kernel_canary_initialization_failure_also_cleans_up(monkeypatch,stage):
    module=host_module();calls=[]
    def command(argv,**kw):
        calls.append(argv)
        if argv[1]==('run' if stage=='start' else 'inspect'):
            raise RuntimeError('synthetic interrupted initialization')
        return SimpleNamespace(stdout=b'[]')
    monkeypatch.setattr(module,'command',command)
    with pytest.raises(RuntimeError):module.enforce_probe('sha256:fixture','nwo-noc-core.slice','internal','172.25.0.2')
    assert calls[-1][1:3]==['rm','-f']


@pytest.mark.parametrize('action',['import-devices','import-customers'])
@pytest.mark.parametrize('healthy',[True,False])
def test_inventory_cli_single_json_preserves_verification_and_rejection(monkeypatch,capsys,request,action,healthy):
    import sys,os
    previous_umask=os.umask(0o077)
    os.umask(previous_umask)
    request.addfinalizer(lambda:os.umask(previous_umask))
    from contextlib import nullcontext
    root=Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root/'scripts/host'))
    import manager
    from policy import Reject
    module=host_module();calls=[]
    def verify():
        print(json.dumps({'checks':{'synthetic_verification':healthy}},indent=2))
        calls.append('verify')
        return 0 if healthy else 1
    def compose(*args,**kwargs):
        calls.append(('compose',args,kwargs))
        return SimpleNamespace(stdout=b'{"status":"preview"}\n')
    host=SimpleNamespace(opt=Path('/synthetic'),environment=lambda:None,state=lambda:{'commit':'fixture'},verify=verify,compose=compose)
    monkeypatch.setattr(manager,'Host',lambda *_:host)
    monkeypatch.setattr(manager,'operation_lock',lambda *_:nullcontext())
    monkeypatch.setattr(module,'source_state',lambda state,*_:state)
    monkeypatch.setattr(module,'private_file',lambda *a,**k:b'{}')
    monkeypatch.setattr(sys,'argv',['core_monitoring.py',action,'--snapshot-file','/synthetic/input.json','--administrator','admin'])
    if healthy:
        module.main()
        output=capsys.readouterr()
        assert json.loads(output.out)=={'status':'preview'}
        assert json.loads(output.err)=={'checks':{'synthetic_verification':True}}
        assert calls[0]=='verify' and len(calls)==2
        assert calls[1][2]['data']==b'{}'
    else:
        with pytest.raises(Reject):module.main()
        output=capsys.readouterr()
        assert not output.out and json.loads(output.err)=={'checks':{'synthetic_verification':False}}
        assert calls==['verify']
