"""Real installed Ubuntu core activation against TLS fixtures on internal Docker.

Invoked only by disposable installer acceptance, never against an owner VM.
"""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/host"))


def occupied_subnets(networks):
    """Docker host/none networks legitimately report IPAM.Config=null."""
    result = []
    for network in networks:
        for config in (network.get('IPAM') or {}).get('Config') or []:
            if config.get('Subnet'):
                result.append(ipaddress.ip_network(config['Subnet']))
    return result


def fixture_status(info):
    """Bounded diagnostics only; never environment, credentials or private URLs."""
    state = info['State']
    return {'status':state['Status'],'running':state['Running'],
            'oom_killed':state['OOMKilled'],'exit_code':state['ExitCode'],
            'restart_count':info['RestartCount'],
            'memory_limit_bytes':info['HostConfig']['Memory'],
            'health':state.get('Health',{}).get('Status','unavailable')}


def fixture_diagnostics(run, names):
    result = []
    for name in names:
        info = json.loads(run(['docker','inspect',name]).stdout)[0]
        row = fixture_status(info)
        pid = info['State']['Pid']
        if pid:
            try:
                group = Path('/sys/fs/cgroup') / Path(f'/proc/{pid}/cgroup').read_text().strip().removeprefix('0::').lstrip('/')
                row['memory_events'] = {k:int(v) for k,v in (line.split() for line in (group/'memory.events').read_text().splitlines()) if k in {'low','high','max','oom','oom_kill','oom_group_kill'}}
                row['memory_current_bytes'] = int((group/'memory.current').read_text())
                row['memory_peak_bytes'] = int((group/'memory.peak').read_text())
            except (OSError,ValueError): row['cgroup_measurements'] = 'unavailable'
        # A restarted fixture may have cleared State.OOMKilled; retain actual
        # daemon event counts as well, without exporting event attributes.
        events = run(['docker','events','--since','30m','--until',datetime.now(timezone.utc).isoformat(),
                      '--filter','container='+info['Id'],'--format','{{json .}}']).stdout
        row['oom_events'] = sum(json.loads(line).get('Action')=='oom' for line in events.splitlines() if line)
        result.append(row)
    return result


def acceptance(work, passed):
    import manager
    import core_monitoring as core
    host = manager.Host(manager.parser().parse_args(["verify", "--controlled-test"]))
    host.environment()
    state = host.state(); release = host.opt / "releases" / state["commit"]
    state = core.source_state(state, release)
    if os.geteuid() != 0 or state.get("purpose") != "controlled-test" or not str(work).startswith("/var/tmp/"):
        raise RuntimeError("Only independent disposable Ubuntu acceptance may create these fixtures")
    folder = work / "core-fixture"; folder.mkdir(mode=0o700)
    runtime = folder / "runtime"; runtime.mkdir(mode=0o700); os.chown(runtime, 10001, 10001)
    image = json.loads((release / "release.json").read_text())["approval"]["images"]["backend"]
    run = manager.run
    network = state["project"] + "-core-egress"
    # Separate INTERNAL network: fixtures can never reach owner/Internet equipment.
    existing = json.loads(run(["docker", "network", "inspect", *run(["docker", "network", "ls", "-q"]).stdout.decode().split()]).stdout)
    used = occupied_subnets(existing)
    candidates = [ipaddress.ip_network(f"172.29.{i}.0/24") for i in range(231, 241)]
    subnet = next(n for n in candidates if not any(n.version == a.version and n.overlaps(a) for a in used))
    run(["docker", "network", "create", "--internal", "--subnet", str(subnet), "--label=nwo.noc.core-managed=1", network])
    addresses = [str(subnet.network_address + i) for i in (10, 11, 12)]
    # Synthetic server trust, NEVER installed as a host-wide trust bypass.
    run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
         "-subj", "/CN=NOC synthetic core acceptance", "-addext", "basicConstraints=critical,CA:TRUE",
         "-addext", "subjectAltName=" + ",".join([*("IP:" + a for a in addresses), "DNS:router6.core.invalid", "DNS:router7.core.invalid", "DNS:uisp.core.invalid"]),
         "-keyout", str(runtime / "key.pem"), "-out", str(runtime / "ca.pem")])
    script = runtime / "server.py"; shutil.copyfile(ROOT / "tests/installer/core_fixture_server.py", script)
    for path in runtime.iterdir(): os.chown(path, 10001, 10001); path.chmod(0o400)
    fixtures = []
    for mode, address in zip(("router6", "router7", "uisp"), addresses):
        name = state["project"] + "-" + mode
        run(["docker", "run", "-d", "--name", name, "--restart=unless-stopped", "--network", network, "--ip", address,
             "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges:true", "--user=10001:10001",
             "--tmpfs=/tmp:rw,noexec,nosuid,size=1m", "--health-cmd=test -f /tmp/core-fixture-ready",
             "--health-interval=1s", "--health-timeout=2s", "--health-retries=60",
             "--memory=128m", "--cpus=.25", "--sysctl=net.ipv4.ip_unprivileged_port_start=0",
             "--env=NOC_CORE_FIXTURE=synthetic-only", "--env=PYTHONDONTWRITEBYTECODE=1",
             "--env=SECRET_KEY=synthetic-core-fixture-32-characters-secret", "--env=ADMIN_PASSWORD=synthetic-fixture-password",
             "--env=DATABASE_URL=sqlite://", "--env=OFFLINE_MODE=true", "--env=APP_ENV=staging",
             "--mount", f"type=bind,src={runtime},dst=/fixtures,readonly", "--entrypoint=python", image,
             "/fixtures/server.py", mode])
        fixtures.append(name)
    deadline = time.monotonic()+60
    while time.monotonic()<deadline:
        ready = json.loads(run(["docker", "inspect", *fixtures]).stdout)
        if all(r["State"].get("Health",{}).get("Status")=="healthy" for r in ready): break
        time.sleep(1)
    else: raise RuntimeError("Bounded TLS fixture initialization did not become ready; no activation attempted")
    def execute(code):
        return host.compose(release, state, "exec", "-T", "backend", "python", "-c", code).stdout
    seed = """from app.core.database import SessionLocal
from app.models.entities import Site
import json
with SessionLocal() as db:
 s=Site(name='Synthetic core WISP tower',site_type='tower');db.add(s);db.commit();print(json.dumps({'site_id':s.id}))
"""
    seeded = json.loads(execute(seed))
    native_input = folder / "native-inventory.json"
    core.write(native_input, json.dumps({'format':'noc-native-inventory-v1','devices':[
        {'external_id':'core-native-'+str(i),'name':'Synthetic core router '+str(i),'address':address,'site_id':seeded['site_id']}
        for i,address in enumerate(addresses[:2])]}))
    native_cli = ["python3",str(release/"scripts/host/core_monitoring.py"),"import-devices","--snapshot-file",str(native_input),"--administrator","admin"]
    preview = json.loads(run(native_cli).stdout)
    if preview['status']!='preview' or preview['collector_activation']: raise RuntimeError('Native enrollment preview violated boundary')
    enrolled = json.loads(run([*native_cli,"--approve-sha256",preview['source_sha256']]).stdout)
    ids = [d['device_id'] for d in enrolled['devices']]
    if enrolled['created']!=2 or len(set(ids))!=2: raise RuntimeError('Canonical native fleet enrollment failed')
    passed('core_actual_reviewed_native_equipment_enrollment_without_network_access')
    inputs = folder / "scope"
    key = folder / "disposable-authority.key"
    authority = Path("/etc/nwo-noc-monitoring.pub")
    if authority.exists(): raise RuntimeError("Never replace an existing monitoring authority")
    run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(key)])
    run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(authority)]); authority.chmod(0o600)
    ca_input = folder / "approved-ca.pem"; core.write(ca_input, (runtime / "ca.pem").read_bytes())
    from terminal_driver import interact
    answers = []
    for ident, address, name in zip(ids, addresses[:2],('router6','router7')):
        answers.extend([("Canonical MikroTik inventory device ID", str(ident)), ("Approved management IPv4 address", address), ("Certificate DNS name", name+'.core.invalid'),
                        ("Dedicated read/API username", "fixture-reader"), ("Read-only API-SSL password (hidden): ", "synthetic-core-only-password"),
                        ("Collect documented OSPF neighbors?", "yes"), ("Collect documented health/connection tracking?", "yes")])
    answers.extend([("Canonical MikroTik inventory device ID", ""), ("Approved UISP HTTPS IP origin", "https://uisp.core.invalid"),
                    ("Approved UISP management IPv4 address", addresses[2]),
                    ("Dedicated read-only UISP token (hidden): ", "synthetic-uisp-read-token"),
                    ("Separate read-only pilot authorization reference", "disposable offline TLS fixtures")])
    prepared = interact(["python3", release / "scripts/host/core_monitoring.py", "prepare", "--scope-directory", inputs,
                         "--ca-file", ca_input, "--authority-file", authority, "--controlled-fixture", "--poll-interval-seconds", "60"],
                        answers, secrets=("synthetic-core-only-password", "synthetic-uisp-read-token"),
                        timeout=240, evidence=work / "core-interactive-terminal")
    if prepared.returncode: raise RuntimeError("Actual core preparation dialog failed; protected transcript retained")
    passed("core_actual_controlling_terminal_enrollment_no_password_echo")
    run(["openssl", "pkeyutl", "-sign", "-inkey", str(key), "-rawin", "-in", str(inputs / "authorization.json"), "-out", str(inputs / "authorization.sig")])
    os.chown(inputs / "authorization.sig", 10001, 10001); (inputs / "authorization.sig").chmod(0o400)
    bad_scope = folder / "invalid-signature"; shutil.copytree(inputs, bad_scope)
    os.chown(bad_scope,10001,10001)
    (bad_scope / "authorization.sig").write_bytes(b"0"*64)
    for file in bad_scope.iterdir(): os.chown(file,10001,10001);file.chmod(0o400)
    entry = ["python3", str(release / "scripts/host/core_monitoring.py")]
    invalid = run([*entry, "activate", "--scope-directory", str(bad_scope)], check=False)
    if invalid.returncode == 0 or core.active(host): raise RuntimeError("Invalid signature activated collectors")
    passed("core_actual_invalid_activation_keeps_offline_installation")
    run([*entry, "activate", "--scope-directory", str(inputs)])
    passed("core_actual_kernel_egress_enforcement_and_scoped_activation")
    query = f'''from app.core.database import SessionLocal
from app.models.entities import TelemetrySample,MonitoringAlert,MonitoringReceipt,Device,Integration,MonitoringJob,MonitoringAttempt
from app.integrations.read_only import ERROR_CODES
from sqlalchemy import select,func
import json
with SessionLocal() as db:
 counts=[db.scalar(select(func.count()).select_from(TelemetrySample).where(TelemetrySample.device_id==i)) for i in {ids!r}]
 receipts=db.scalar(select(func.count()).select_from(MonitoringReceipt).where(MonitoringReceipt.job_key.in_({['mikrotik:' + str(i) for i in ids]!r})))
 alerts=db.scalar(select(func.count()).select_from(MonitoringAlert).where(MonitoringAlert.device_id.in_({ids!r}),MonitoringAlert.state=='active'))
 u=db.scalar(select(Integration).where(Integration.name=='uisp'))
 radio=db.scalar(select(Device).where(Device.source=='uisp',Device.external_id=='core-synthetic-radio'))
 jobs=[{{'key':r.key,'state':r.state,'failures':r.failures,'successes':r.successes,'last_error':r.last_error if r.last_error in ERROR_CODES else ('other_failure' if r.last_error else None),'next_due_at':r.next_due_at.isoformat()}} for r in db.scalars(select(MonitoringJob).where(MonitoringJob.device_id.in_({ids!r}))) ]
 attempts=[{{'job':r.job_key,'result':r.result,'duration_ms':r.duration_ms}} for r in db.scalars(select(MonitoringAttempt).where(MonitoringAttempt.job_key.in_({['mikrotik:' + str(i) for i in ids]!r})).order_by(MonitoringAttempt.started_at.desc()).limit(12))]
 print(json.dumps({{'counts':counts,'receipts':receipts,'alerts':alerts,'uisp':bool(u and u.last_success_at),'radio':radio.id if radio else None,'jobs':jobs,'attempts':attempts}}))
'''
    started = time.monotonic(); latest = None
    while time.monotonic() - started < 210:
        latest = json.loads(execute(query))
        if min(latest["counts"]) >= 3 and latest["alerts"] >= 2 and latest["uisp"] and latest["radio"]:
            break
        time.sleep(4)
    else:
        diagnostic = {'monitoring':latest,'fixtures':fixture_diagnostics(run,fixtures)}
        (work/'core-fixture-diagnostic.json').write_text(json.dumps(diagnostic,indent=2))
        raise RuntimeError("Core TLS fixture telemetry/alerts deadline: " + json.dumps(diagnostic))
    diagnostic = {'monitoring':latest,'fixtures':fixture_diagnostics(run,fixtures)}
    (work/'core-fixture-diagnostic.json').write_text(json.dumps(diagnostic,indent=2))
    passed("core_simultaneous_routeros6_7_three_samples_and_degradation_alerts")
    passed("core_actual_tls_uisp_get_collection")
    timestamp = (datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
    imported_ids = ids + [latest['radio']]
    snapshot = {"schema_version": "noc-powercode-export-v1", "snapshot_id": "core-operator-fixture", "cursor": "local-inventory-only",
                "mode": "full", "complete": True, "as_of": timestamp,
                "accounts": [{"external_id": "core-fixture-account-"+str(i), "updated_at": timestamp} for i in imported_ids],
                "services": [{"external_id": "core-fixture-service-"+str(i), "account_id": "core-fixture-account-"+str(i),
                              "status": "active", "service_type": "wireless", "updated_at": timestamp} for i in imported_ids]}
    input_file = folder / "customer-inventory.json"
    core.write(input_file, json.dumps(snapshot))
    digest = hashlib.sha256(input_file.read_bytes()).hexdigest()
    cli = ["python3", str(release / "scripts/host/core_monitoring.py"), "import-customers", "--snapshot-file", str(input_file), "--administrator", "admin"]
    preview = run(cli)
    if b'"status": "preview"' not in preview.stdout: raise RuntimeError("Actual inventory preview failed")
    committed = run([*cli, "--approve-sha256", digest])
    if b'"status": "committed"' not in committed.stdout: raise RuntimeError("Actual inventory commit failed")
    passed("core_actual_administrator_reviewed_local_inventory_import")
    customer = f'''from app.core.database import SessionLocal
from app.models.entities import Device
from app.customers.models import CustomerService
from app.customer_health import service
from sqlalchemy import select
import json
with SessionLocal() as db:
 for i in {imported_ids!r}:
  d=db.get(Device,i);d.wisp_site_id={seeded['site_id']}
  s=db.scalar(select(CustomerService).where(CustomerService.external_id=='core-fixture-service-'+str(i)))
  assert s
  s.device_id=i;s.site_id={seeded['site_id']};s.mapping_state='verified'
 db.flush();summary=service.summary(db);rows=service.fleet(db,limit=100)
 assert summary['counts_reconciled']
 assert all(r['health']['state']=='degraded' for r in rows if r['device_id'] in {ids!r})
 db.commit();print(json.dumps({{'counts_reconciled':True,'native_degradation_correlated':True,'attention':summary['services_requiring_attention']}}))
'''
    health = json.loads(execute(customer)); passed("core_customer_health_canonical_correlated_degradation")
    for name in fixtures:
        records = [json.loads(line) for line in run(["docker", "logs", name]).stdout.splitlines() if line.startswith(b'{')]
        if not records or any(not r["accepted"] for r in records): raise RuntimeError("Unexpected fixture operation")
    passed("core_protocol_trace_contains_authentication_and_approved_reads_only")
    check = run(["docker", "inspect", *host.compose(release, state, "ps", "-q").stdout.decode().split()]).stdout
    if b"synthetic-core-only-password" in check or b"synthetic-uisp-read-token" in check:
        raise RuntimeError("Plaintext credential escaped into container metadata")
    passed("core_encrypted_credentials_absent_from_docker_metadata")
    run([*entry, "disable"])
    if core.active(host) or host.verify()!=0: raise RuntimeError("Supported offline return failed")
    after = json.loads(execute(query))
    if after['receipts'] < latest['receipts'] or any(a<b for a,b in zip(after['counts'],latest['counts'])):
        raise RuntimeError("Offline return lost durable data")
    passed("core_actual_supported_offline_return_preserves_samples_and_credentials")
    run([*entry, "activate", "--scope-directory", str(inputs)])
    passed("core_actual_explicit_reactivation_within_signed_scope")
    # Reproduce Docker's normal dynamic-IP lifecycle deterministically. Restart
    # only these disposable local services in reverse address order, then use
    # the supported host startup path; signed management scope must not change.
    old_addresses = core.current_internal(host, release, state)
    authorization_before = (host.etc / 'core-readonly/runtime/authorization.json').read_bytes()
    host.stop_ingress(); host.stop_apps(release, state)
    host.compose(release, state, 'exec', '-T', 'redis', 'redis-cli', 'SAVE')
    host.compose(release, state, 'stop', 'db', 'redis')
    order = sorted(old_addresses, key=lambda name: ipaddress.ip_address(old_addresses[name]), reverse=True)
    for name in order:
        host.compose(release, state, 'up', '-d', '--wait', '--wait-timeout', '180', name)
    new_addresses = core.current_internal(host, release, state)
    if new_addresses == old_addresses: raise RuntimeError('Required private endpoint reassignment was not exercised')
    host.start(release, state); host.start_ingress(release, state)
    if not core.active(host) or host.verify() != 0:
        raise RuntimeError('Managed private service rebinding did not preserve the authorized worker')
    if (host.etc / 'core-readonly/runtime/authorization.json').read_bytes() != authorization_before:
        raise RuntimeError('Private service rebinding changed signed management authority')
    if json.loads((host.lib / 'core-readonly/internal-addresses.json').read_bytes()) != new_addresses:
        raise RuntimeError('Private service rebinding did not use verified current endpoints')
    passed('core_actual_dynamic_private_endpoint_recovery_without_scope_change')
    # The supported boot/backup service deliberately cannot write /etc. Prove
    # that constraint, then restart through the ACTUAL hardened service, not a
    # root shell that silently has broader mount permissions.
    probe = '''import os,errno,json,uuid
from pathlib import Path
for directory in ('/etc/nwo-noc','/etc/systemd/system'):
 p=Path(directory)/('.noc-readonly-probe-'+uuid.uuid4().hex)
 try:
  fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd);p.unlink()
 except OSError as error:
  assert error.errno==errno.EROFS
 else: raise RuntimeError('Required protected directory was writable')
print(json.dumps({'protected_etc_read_only':True}))
'''
    guarded = run(['systemd-run','--quiet','--wait','--pipe','--collect',
                   '--property=ProtectSystem=strict','--property=PrivateNetwork=yes',
                   '--property=ReadWritePaths=/var/lib/nwo-noc /var/log/nwo-noc /var/backups/nwo-noc /run/lock /run/nwo-noc-ingress',
                   '/usr/bin/python3','-c',probe])
    if b'"protected_etc_read_only": true' not in guarded.stdout: raise RuntimeError('Required service sandbox evidence absent')
    passed('core_actual_protected_etc_constraint_reproduced')
    run(['systemctl','restart','nwo-noc.service'])
    if not core.active(host) or host.verify()!=0: raise RuntimeError('Actual hardened service suspended the authorized collector')
    passed('core_actual_hardened_service_restart_preserves_monitoring')
    planner_id = host.compose(release, state, 'ps', '--all', '-q', 'planning-worker').stdout.decode().strip()
    planner = json.loads(run(['docker','inspect',planner_id]).stdout)[0]
    if planner['State']['Running'] or planner['HostConfig']['RestartPolicy']['Name']!='no':
        raise RuntimeError('Excluded planning worker retained a restart-capable configuration')
    passed('core_excluded_planning_worker_has_no_restart_policy')
    result = {"status": "PASS", "controlled_internal_fixtures_only": True, "simultaneous_native_devices": 2,
              "native_samples": latest["counts"], "receipts": latest["receipts"], "degradation_alerts": latest["alerts"],
              "customer_health": health, "private_endpoint_rebinding": True, "production_authorized": False}
    (work / "core-acceptance.json").write_text(json.dumps(result, indent=2))
    return result
