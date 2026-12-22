#!/usr/bin/env python3
"""Explicit signed read-only collector activation; offline host policy is unchanged.

No device requests during preparation. Only the worker obtains egress; the GUI,
database, public gateways and all other workers remain on the internal network.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from policy import Reject, private_file
from artifacts import verify_signature


def command(argv, *, timeout=60, check=True, data=None):
    programs = {"docker": "/usr/bin/docker", "systemctl": "/usr/bin/systemctl", "openssl": "/usr/bin/openssl"}
    if not argv or argv[0] not in programs:
        raise Reject("Only fixed local profile tools are permitted")
    docker = argv[0] == 'docker'
    argv = [programs[argv[0]], *(['--host=unix:///var/run/docker.sock'] if docker else []), *argv[1:]]
    env = {k:v for k,v in os.environ.items() if k not in {'DOCKER_HOST','DOCKER_CONTEXT','DOCKER_TLS','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH'} and not k.startswith('COMPOSE_')}
    result = subprocess.run(argv, input=data, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if check and result.returncode:
        from manager import retain_command_stderr
        evidence = retain_command_stderr("/var/log/nwo-noc", result.stderr)
        raise Reject(f"Read-only {Path(argv[0]).name} command failed (exit {result.returncode}); private diagnostics: {evidence or 'unavailable'}")
    return result


def policy(release):
    spec = importlib.util.spec_from_file_location("noc_core_policy", release / "backend/app/core_readonly_policy.py")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def authorized(etc, release, state, *, directory=None):
    directory = directory or etc / "core-readonly/runtime"
    raw = private_file(directory / "authorization.json", owner=10001)
    authority = private_file(Path("/etc/nwo-noc-monitoring.pub"))
    try:
        verify_signature(raw, private_file(directory / "authorization.sig", owner=10001), authority)
    except ValueError:
        raise Reject("Independent monitoring signature invalid; collectors remain offline") from None
    if private_file(directory / "authority.pem", owner=10001) != authority:
        raise Reject("Monitoring authority differs from independently trusted key")
    identity = hashlib.sha256(Path("/etc/machine-id").read_bytes().strip()).hexdigest()
    p = policy(release)
    scope = p.validate_scope(raw, commit=state["commit"], tree=state["tree"], machine=identity)
    for name, key in (("ca.pem", "ca_sha256"), ("credentials.enc", "credentials_sha256")):
        if p.digest(private_file(directory / name, owner=10001)) != scope[key]:
            raise Reject("Signed monitoring input checksum mismatch")
    return scope


def write(path, data, *, owner=0):
    from manager import atomic
    if isinstance(data, bytes):
        temporary = Path(str(path) + ".new-" + uuid.uuid4().hex)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    else:
        atomic(path, data)
    os.chown(path, owner, owner)
    directory = os.open(Path(path).parent, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(directory)
    finally: os.close(directory)


def source_state(state, release):
    metadata = json.loads(private_file(release / "release.json"))
    if metadata["approval"]["commit"] != state["commit"]:
        raise Reject("Installed source identity mismatch")
    return state | {"tree": metadata["approval"]["tree"]}


def active(host):
    marker = host.lib / "core-readonly.active"
    return marker.exists() or marker.is_symlink()


def withdraw(host):
    marker = host.lib / "core-readonly.active"
    marker.unlink()
    directory = os.open(host.lib, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(directory)
    finally: os.close(directory)


def composition(host):
    if not active(host): return []
    marker = private_file(host.lib / "core-readonly.active")
    if marker != b"core-readonly-pilot\n": raise Reject("Invalid read-only activation marker")
    path = host.lib / "core-readonly/compose.json"
    value = json.loads(private_file(path))
    if (set(value) != {"services", "networks"} or set(value["services"]) != {"worker", "planning-worker"}
            or value["services"]["planning-worker"] != {"restart": "no"}):
        raise Reject("Read-only overlay may enable only the collector and suppress planning restart")
    return ["-f", str(path)]


def scope_configuration(host, release, state):
    state = source_state(state, release)
    scope = authorized(host.etc, release, state)
    addresses = json.loads(private_file(host.lib / "core-readonly/internal-addresses.json"))
    expected = overlay(scope, host.etc / "core-readonly/runtime", addresses, state, hashlib.sha256(private_file(host.etc / "core-readonly/runtime/authorization.json", owner=10001)).hexdigest())
    if json.loads(private_file(host.lib / "core-readonly/compose.json")) != expected:
        raise Reject("Read-only overlay differs from signed scope")
    unit = Path("/etc/systemd/system/nwo-noc-core.slice")
    text = private_file(unit).decode()
    if text != slice_content() or unit.is_symlink():
        raise Reject("Kernel read-only scope configuration mismatch")
    net = json.loads(command(["docker", "network", "inspect", state["project"]+"-core-egress"]).stdout)[0]
    if bool(net["Internal"]) != (scope["environment"] == "controlled-fixture") or net.get("Labels", {}).get("nwo.noc.core-managed") != "1":
        raise Reject("Core network isolation/ownership differs from authorization")
    return scope, addresses


def current_internal(host, release, state):
    """Resolve only image-verified services on this installation's private network."""
    ids = host.compose(release, state, "ps", "-q", "db", "redis").stdout.decode().split()
    services = json.loads(command(["docker", "inspect", *ids]).stdout)
    images = json.loads(private_file(release / "release.json"))["approval"]["images"]
    network = state["project"] + "_isolated"
    net = json.loads(command(["docker", "network", "inspect", network]).stdout)[0]
    if not net["Internal"] or net.get("Labels", {}).get("com.docker.compose.project") != state["project"]:
        raise Reject("Existing private installation network identity mismatch")
    current = {}
    for service in services:
        labels = service["Config"]["Labels"]
        name = labels.get("com.docker.compose.service")
        if name not in {"db", "redis"} or name in current or labels.get("com.docker.compose.project") != state["project"]:
            raise Reject("Existing database/cache container identity mismatch")
        expected = json.loads(command(["docker", "image", "inspect", images["postgres" if name == "db" else "redis"]]).stdout)[0]["Id"]
        networks = service["NetworkSettings"]["Networks"]
        if service["Image"] != expected or not service["State"]["Running"] or set(networks) != {network}:
            raise Reject("Verified running private database/cache required")
        current[name] = policy(release).management_address(networks[network]["IPAddress"])
    if set(current) != {"db", "redis"} or len(set(current.values())) != 2:
        raise Reject("Unique existing private database/cache endpoints required")
    return current


def validate_active(host, release, state):
    scope, addresses = scope_configuration(host, release, state)
    current = current_internal(host, release, state)
    if current != addresses:
        raise Reject("Internal database/cache bindings changed; use the verified managed service restart")
    verify_kernel_scope(scope_addresses(scope, addresses))
    return scope


def refresh_internal(host, release, state):
    """Docker may reassign private IPs on reboot; never change signed destinations.

    Validate the old configuration, signed authority and actual local service/
    network/image identities before stopping the worker and replacing bindings.
    A partial update fails closed on the next validation. Kernel probes still
    precede worker startup; this cannot authorize a new management endpoint.
    """
    scope, old = scope_configuration(host, release, state)
    current = current_internal(host, release, state)
    if current == old: return
    host.compose(release, state, "stop", "worker")
    target = host.lib / "core-readonly"
    runtime = host.etc / "core-readonly/runtime"
    write(target / "compose.json", json.dumps(overlay(scope, runtime, current, source_state(state, release),
          hashlib.sha256(private_file(runtime / "authorization.json", owner=10001)).hexdigest())))
    write(target / "internal-addresses.json", json.dumps(current))
    host.event("core_readonly_private_bindings_refreshed", management_scope_changed=False)


def slice_content():
    # Immutable host unit: reboot starts with no permitted destination. Only
    # PID1's supported runtime resource API applies the verified authorization.
    return "[Unit]\nDescription=NOC authorized read-only collector boundary\n[Slice]\nIPAddressDeny=any\n"


def scope_addresses(scope, addresses):
    allowed = set(addresses.values()) | {"127.0.0.1"} | {d["address"] for d in scope["devices"]}
    if scope["uisp_origin"]: allowed.add(scope["uisp_address"])
    return allowed


def verify_kernel_scope(addresses):
    import ipaddress
    def actual(name):
        value = command(["systemctl", "show", "nwo-noc-core.slice", "--property="+name, "--value"]).stdout.decode().split()
        return {str(ipaddress.ip_network(v, strict=False)) for v in value}
    expected = {str(ipaddress.ip_network(a+"/32")) for a in addresses}
    if actual("IPAddressAllow") != expected or actual("IPAddressDeny") != {"0.0.0.0/0", "::/0"}:
        raise Reject("Actual kernel scope properties differ from signed authorization")


def apply_kernel_scope(addresses):
    command(["systemctl", "start", "nwo-noc-core.slice"])
    # Clear first: list-valued systemd properties may append. The intermediate
    # state denies all traffic, never widens it. No writes to protected /etc.
    command(["systemctl", "set-property", "--runtime", "nwo-noc-core.slice", "IPAddressAllow=", "IPAddressDeny=any"])
    command(["systemctl", "set-property", "--runtime", "nwo-noc-core.slice", "IPAddressAllow="+" ".join(a+"/32" for a in sorted(addresses))])
    verify_kernel_scope(addresses)


def boot_guard(host, release, state):
    if not active(host): return
    stage = "private_bindings"
    try:
        refresh_internal(host, release, state)
        scope, addresses = scope_configuration(host, release, state)
        host.compose(release, state, "stop", "worker")
        stage = "runtime_kernel_scope"
        apply_kernel_scope(scope_addresses(scope, addresses))
        validate_active(host, release, state)
        image = json.loads(private_file(release / "release.json"))["approval"]["images"]["backend"]
        db_id = host.compose(release, state, "ps", "-q", "db").stdout.decode().strip()
        db = json.loads(command(["docker", "inspect", db_id]).stdout)[0]
        network, value = next(iter(db["NetworkSettings"]["Networks"].items()))
        stage = "kernel_probes"
        proof = enforce_probe(image, "nwo-noc-core.slice", network, value["IPAddress"])
        write(host.lib / "core-readonly/enforcement.json", json.dumps(proof))
        host.event("core_readonly_boot_policy_verified", production_authorized=False)
    except Exception as error:
        # Scope expiry, foreign-host restore or absent independent trust returns
        # to the supported offline worker. No credential/data/history deletion.
        host.compose(release, state, "stop", "worker")
        withdraw(host)
        host.event("core_readonly_scope_suspended", reason="scope_or_host_validation_failed", stage=stage, error_type=type(error).__name__)


def inspect_worker(host, release, state):
    ids = host.compose(release, state, "ps", "-q", "worker", "db", "redis").stdout.decode().split()
    result = json.loads(command(["docker", "inspect", *ids]).stdout)
    services = {r["Config"]["Labels"]["com.docker.compose.service"]: r for r in result}
    if set(services) != {"worker", "db", "redis"}:
        raise Reject("Healthy existing offline worker/database/cache required")
    networks = services["worker"]["NetworkSettings"]["Networks"]
    if len(networks) != 1:
        raise Reject("Activate only from the verified offline deployment")
    network = next(iter(networks))
    addresses = {name: services[name]["NetworkSettings"]["Networks"][network]["IPAddress"] for name in ("db", "redis")}
    return services, network, addresses


def enforce_probe(image, parent, network, allowed_ip):
    """Real positive/negative TCP probes against a disposable sibling fixture only.

    systemd may silently ignore IPAddressDeny without BPF support, so inspecting
    unit properties alone is not acceptance. No management endpoint is probed.
    """
    canary = "noc-core-denial-" + uuid.uuid4().hex
    server = """import socket
s=socket.socket(); s.bind(('0.0.0.0',18091)); s.listen(16)
while True:
    connection,_=s.accept(); connection.close()
"""
    try:
        command(["docker", "run", "-d", "--name", canary, "--network", network, "--read-only", "--cap-drop=ALL",
                 "--security-opt=no-new-privileges:true", "--memory=128m", "--cpus=.25", "--user=10001:10001",
                 "--entrypoint=python", image, "-c", server])
        inspection = json.loads(command(["docker", "inspect", canary]).stdout)[0]
        denied_ip = inspection["NetworkSettings"]["Networks"][network]["IPAddress"]
    except Exception:
        command(["docker", "rm", "-f", canary], check=False)
        raise
    script = f"""import socket,json
a=socket.socket(); a.settimeout(2)
r=a.connect_ex(({denied_ip!r},18091)); a.close()
b=socket.socket(); b.settimeout(2)
ok=b.connect_ex(({allowed_ip!r},5432))==0; b.close()
u=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); u.settimeout(2)
try:
    u.sendto(b'0',('127.0.0.11',53)); dns=False
except PermissionError:
    dns=True
print(json.dumps({{'denied':r!=0,'allowed':ok,'dns_denied':dns,'cgroup':open('/proc/self/cgroup').read()}}))
"""
    base = ["docker", "run", "--rm", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges:true",
            "--network", network, "--memory=128m", "--cpus=.25", "--user=10001:10001", "--entrypoint=python"]
    try:
        control = json.loads(command([*base, image, "-c", script]).stdout)
        protected = json.loads(command([*base, "--cgroup-parent=" + parent, image, "-c", script]).stdout)
        if control["denied"] or not control["allowed"] or not protected["denied"] or not protected["allowed"] or not protected["dns_denied"]:
            raise Reject("Kernel egress enforcement failed actual allow/deny probes; remain offline")
        # cgroup namespaces can render '/', so verify the HOST process cgroup
        # separately for the actual persistent worker after activation.
        return {"unrestricted_control_reachable": True, "scope_denied_unapproved_peer": True, "scope_allowed_database": True, "docker_dns_relay_denied": True}
    finally:
        command(["docker", "rm", "-f", canary], check=False)


def overlay(scope, directory, addresses, state, authorization_sha256):
    from urllib.parse import urlsplit
    hosts = dict(addresses)
    if scope["uisp_origin"]:
        name = urlsplit(scope["uisp_origin"]).hostname
        if name != scope["uisp_address"]: hosts[name] = scope["uisp_address"]
    return {"services": {"worker": {
        "command": ["python", "-m", "app.core_readonly_worker"],
        "restart": "no", "cpus": 2, "mem_limit": "768m",
        "cgroup_parent": "nwo-noc-core.slice",
        "networks": ["isolated", "core-egress"],
        "extra_hosts": hosts,
        "environment": {"CORE_SOURCE_COMMIT": state["commit"], "CORE_SOURCE_TREE": state["tree"], "CORE_AUTHORIZATION_SHA256": authorization_sha256},
        "volumes": [f"{directory}:/run/nwo-noc-core:ro", "/etc/machine-id:/run/nwo-noc-machine-id:ro"],
    }, "planning-worker": {"restart": "no"}}, "networks": {"core-egress": {"external": True, "name": state["project"] + "-core-egress"}}}


def disable(host, release, state):
    target = host.etc / "core-readonly"
    # Revoke reads before depending on Docker availability. Workers revalidate
    # this exact file at transport boundaries; preserve the signed bytes.
    authorization = target / "runtime/authorization.json"
    if active(host) and authorization.exists():
        os.replace(authorization, target / "runtime/authorization.revoked")
        directory = os.open(target / "runtime", os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
    # Stop using the known overlay before withdrawing it. No volume/data deletion.
    if active(host):
        host.compose(release, state, "stop", "worker")
        withdraw(host)
    host.compose(release, state, "up", "-d", "--wait", "--wait-timeout", "180", "worker", "planning-worker")
    command(["systemctl", "stop", "nwo-noc-core.slice"], check=False)
    host.event("core_readonly_disabled", data_preserved=True)


def activate(host, release, state, source):
    if host.args.rehearsal or host.guard.exists() or state.get("status") != "ready":
        raise Reject("Independent healthy Ubuntu installation required; recovery gate retained")
    if active(host):
        raise Reject("Disable the existing profile before replacing its scope")
    if source.resolve().is_relative_to((host.etc / 'core-readonly').resolve()):
        raise Reject("Prepare a separate scope directory; never replace active/recovery inputs in place")
    if host.verify() != 0:
        raise Reject("Existing installation verification failed; do not activate")
    scope = authorized(host.etc, release, state, directory=source)
    host.event("core_readonly_scope_verified", environment=scope["environment"], devices=len(scope["devices"]))
    services, network, addresses = inspect_worker(host, release, state)
    docker = json.loads(command(["docker", "info", "--format", "{{json .}}" ]).stdout)
    if docker.get("CgroupDriver") != "systemd" or docker.get("CgroupVersion") != "2":
        raise Reject("Enforced systemd cgroupv2 required for scoped egress")
    ips = sorted({d["address"] for d in scope["devices"]} | set(addresses.values()) | {"127.0.0.1"})
    if scope["uisp_origin"]:
        from urllib.parse import urlsplit
        ips.append(scope["uisp_address"])
    network_name = state["project"] + "-core-egress"
    found = command(["docker", "network", "inspect", network_name], check=False)
    internal = scope["environment"] == "controlled-fixture"
    if found.returncode:
        command(["docker", "network", "create", "--label=nwo.noc.core-managed=1", *(["--internal"] if internal else []), network_name])
    else:
        net = json.loads(found.stdout)[0]
        if net.get("Labels", {}).get("nwo.noc.core-managed") != "1" or bool(net.get("Internal")) != internal:
            raise Reject("Dedicated core network ownership/isolation mismatch")
    content = slice_content()
    unit = Path("/etc/systemd/system/nwo-noc-core.slice")
    if unit.is_symlink(): raise Reject("Unsafe managed slice path")
    if unit.exists() and not private_file(unit).startswith(b'[Unit]\nDescription=NOC authorized read-only collector boundary\n'):
        raise Reject("Existing unmanaged slice retained; no configuration overwritten")
    write(unit, content); command(["systemctl", "daemon-reload"]); apply_kernel_scope(set(ips))
    proof = enforce_probe(services["worker"]["Image"], unit.name, network, addresses["db"])
    host.event("core_readonly_kernel_enforcement_verified")
    target = host.etc / "core-readonly"
    if target.exists():
        target.rename(host.etc / ("core-readonly.previous-" + uuid.uuid4().hex))
    target.mkdir(mode=0o700)
    runtime = target / "runtime"; runtime.mkdir(mode=0o700); os.chown(runtime, 10001, 10001)
    for name in ("authorization.json", "authorization.sig", "authority.pem", "ca.pem", "credentials.enc"):
        raw = private_file(source / name, owner=10001)
        write(runtime / name, raw, owner=10001)
    bindings = host.lib / "core-readonly"
    if bindings.exists(): bindings.rename(host.lib / ("core-readonly.previous-" + uuid.uuid4().hex))
    bindings.mkdir(mode=0o700)
    write(bindings / "compose.json", json.dumps(overlay(scope, runtime, addresses, state, hashlib.sha256(private_file(runtime / "authorization.json", owner=10001)).hexdigest())))
    write(bindings / "enforcement.json", json.dumps(proof))
    write(bindings / "internal-addresses.json", json.dumps(addresses))
    # Activation is atomic w.r.t. existing installer operation_lock. On any
    # failure restore the original offline worker; never roll back the database.
    host.compose(release, state, "stop", "worker", "planning-worker")
    write(host.lib / "core-readonly.active", "core-readonly-pilot\n")
    try:
        # A stopped container can still carry its old daemon restart policy.
        # Reconcile the declarative exclusion without starting it or touching
        # persistent planning data. Disable restores the original base policy.
        host.compose(release, state, "up", "--no-start", "--no-deps", "planning-worker")
        host.compose(release, state, "up", "-d", "--wait", "--wait-timeout", "180", "worker")
        worker = host.compose(release, state, "ps", "-q", "worker").stdout.decode().strip()
        info = json.loads(command(["docker", "inspect", worker]).stdout)[0]
        pid = info["State"]["Pid"]
        if "/nwo-noc-core.slice/" not in Path(f"/proc/{pid}/cgroup").read_text():
            raise Reject("Actual worker did not inherit scoped kernel enforcement")
        if host.verify() != 0: raise Reject("Activated runtime verification failed")
        host.event("core_readonly_activation_complete", environment=scope["environment"], production_authorized=False)
    except Exception:
        disable(host, release, state)
        raise


def prepare(host, release, state, destination, ca_file, authority, *, controlled_fixture=False, interval=300):
    """Interactive encrypted enrollment; creates an UNSIGNED scope, never activates."""
    from datetime import datetime, timedelta, timezone
    import secure_terminal
    secure_terminal.require_terminal()
    def ask(prompt):
        with secure_terminal.terminal() as (reader, writer):
            return secure_terminal.ask(reader, writer, prompt)
    if host.verify() != 0:
        raise Reject("Verify the existing installation before entering credentials")
    if not 60 <= interval <= 86400:
        raise Reject("Polling interval must be60–86400seconds")
    if destination.resolve().is_relative_to(release.resolve()):
        raise Reject("Private enrollment belongs outside immutable application source")
    if destination.exists() or destination.is_symlink():
        raise Reject("New private scope directory required; existing enrollment retained")
    if controlled_fixture:
        net = json.loads(command(["docker", "network", "inspect", state["project"] + "-core-egress"]).stdout)[0]
        if state.get("purpose") != "controlled-test" or not net["Internal"] or net.get("Labels", {}).get("nwo.noc.core-managed") != "1":
            raise Reject("Controlled fixtures require an owned internal-only network and controlled installation")
    private_file(host.etc / "keys/notifications", owner=10001, max_bytes=256)
    ca = private_file(ca_file, max_bytes=131072)
    import ssl
    ssl.create_default_context(cadata=ca.decode())
    key = private_file(authority)
    if key != private_file(Path("/etc/nwo-noc-monitoring.pub")):
        raise Reject("Authority must match the independently pinned monitoring key")
    der = command(["openssl", "pkey", "-pubin", "-in", str(authority), "-outform", "DER"]).stdout
    if len(der) != 44 or der[:12] != bytes.fromhex("302a300506032b6570032100"):
        raise Reject("Ed25519 monitoring authority required")
    devices, credentials = [], {}
    print("Prepare named READ-ONLY inventory only. No device connection or activation occurs.")
    while True:
        value = ask("Canonical MikroTik inventory device ID (blank to finish)").strip()
        if not value: break
        if not value.isdecimal() or not 1 <= int(value) <= 2147483647 or int(value) in {d["device_id"] for d in devices}:
            raise Reject("Unique existing canonical device ID required")
        address = policy(release).management_address(ask("Approved management IPv4 address").strip())
        tls_name = ask("Certificate DNS name (blank to verify management IP)").strip() or None
        if tls_name is not None: policy(release).certificate_name(tls_name)
        username = ask("Dedicated read/API username").strip()
        password = secure_terminal.secret("Read-only API-SSL password (hidden): ")
        if (not 1 <= len(username.encode()) <= 64 or not 8 <= len(password.encode()) <= 128
                or any(ord(c)<32 or ord(c)==127 for c in username)):
            raise Reject("Bounded read-only credentials required")
        device = {"device_id": int(value), "address": address, "tls_server_name": tls_name,
                  "collect_ospf": ask("Collect documented OSPF neighbors? [yes/no]").strip() == "yes",
                  "advanced_router": ask("Collect documented health/connection tracking? [yes/no]").strip() == "yes"}
        devices.append(device); credentials[str(int(value))] = {"username": username, "password": password}
        if len(devices) >= 256: break
    uisp = ask("Approved UISP HTTPS IP origin on443 (blank to omit)").strip()
    from urllib.parse import urlsplit
    uisp_address = ""
    if uisp:
        host_name = urlsplit(uisp).hostname
        try: uisp_address = policy(release).management_address(host_name)
        except ValueError:
            policy(release).certificate_name(host_name)
            uisp_address = policy(release).management_address(ask("Approved UISP management IPv4 address").strip())
    token = secure_terminal.secret("Dedicated read-only UISP token (hidden): ") if uisp else ""
    reference = ask("Separate read-only pilot authorization reference").strip()
    if uisp and (not 1 <= len(token) <= 4096 or any(ord(c)<32 or ord(c)==127 for c in token)):
        raise Reject("Bounded printable UISP token required")
    p = policy(release)
    scope = {"format": 1, "purpose": "core-readonly-pilot", "environment": "controlled-fixture" if controlled_fixture else "authorized-pilot",
             "commit": state["commit"], "tree": state["tree"], "machine": p.digest(Path("/etc/machine-id").read_bytes().strip()),
             "expires_at": (datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),
             "approval_reference": reference, "poll_interval_seconds": interval, "devices": devices, "uisp_origin": uisp, "uisp_address": uisp_address,
             "ca_sha256": p.digest(ca), "credentials_sha256": "0"*64}
    p.validate_scope(json.dumps(scope), commit=state["commit"], tree=state["tree"], machine=scope["machine"])
    destination.mkdir(mode=0o700); os.chown(destination, 10001, 10001)
    try:
        image = json.loads(private_file(release / "release.json"))["approval"]["images"]["backend"]
        # Secret plaintext travels through a local pipe, never disk/argv/env/logs.
        code = "from cryptography.fernet import Fernet;from pathlib import Path;import sys;sys.stdout.buffer.write(Fernet(Path('/key').read_bytes()).encrypt(sys.stdin.buffer.read(131073)))"
        payload = json.dumps({"mikrotik": credentials, "uisp_token": token}).encode()
        if len(payload) > 131072: raise Reject("Credential input exceeds bounded envelope")
        encrypted = command(["docker", "run", "-i", "--rm", "--network=none", "--read-only", "--cap-drop=ALL",
                             "--security-opt=no-new-privileges:true", "--user=10001:10001",
                             "--mount", f"type=bind,src={host.etc / 'keys/notifications'},dst=/key,readonly",
                             "--entrypoint=python", image, "-c", code], data=payload).stdout
        scope["credentials_sha256"] = p.digest(encrypted)
        raw = json.dumps(scope, indent=2) + "\n"
        p.validate_scope(raw, commit=state["commit"], tree=state["tree"], machine=scope["machine"])
        for name, value in (("authorization.json", raw), ("credentials.enc", encrypted), ("ca.pem", ca), ("authority.pem", key)):
            write(destination / name, value, owner=10001)
        print("UNSIGNED scope prepared. Independent authority must review/sign exact authorization.json; no collector is enabled.")
    except Exception:
        # Preserve encrypted diagnostics only. No plaintext is retained in scope files.
        raise


def main():
    from manager import Host, parser, operation_lock
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "activate", "disable", "import-customers", "import-devices"))
    p.add_argument("--scope-directory", type=Path)
    p.add_argument("--ca-file", type=Path)
    p.add_argument("--authority-file", type=Path)
    p.add_argument("--snapshot-file", type=Path)
    p.add_argument("--administrator")
    p.add_argument("--approve-sha256")
    p.add_argument("--controlled-fixture", action="store_true")
    p.add_argument("--poll-interval-seconds", type=int, default=300)
    args = p.parse_args()
    os.umask(0o077)
    host = Host(parser().parse_args(["verify"]))
    host.environment()
    with operation_lock(host):
        state = host.state(); release = host.opt / "releases" / state["commit"]
        state = source_state(state, release)
        if args.action == "disable": disable(host, release, state)
        elif args.action in {"import-customers", "import-devices"}:
            if not args.snapshot_file or not args.administrator:
                raise Reject("Healthy installation, private snapshot and existing administrator required")
            # Keep one machine-readable import result on stdout. Verification is
            # still mandatory and its complete diagnostics remain on stderr.
            from contextlib import redirect_stdout
            with redirect_stdout(sys.stderr):
                verified = host.verify()
            if verified != 0:
                raise Reject("Healthy installation, private snapshot and existing administrator required")
            raw = private_file(args.snapshot_file, max_bytes=262144 if args.action == "import-devices" else 4_000_000)
            module = "app.integrations.local_inventory" if args.action == "import-devices" else "app.customers.local_inventory"
            argv = ["exec", "-T", "backend", "python", "-m", module, "--administrator", args.administrator]
            if args.approve_sha256: argv += ["--approve-sha256", args.approve_sha256]
            result = host.compose(release, state, *argv, data=raw)
            print(result.stdout.decode())
            return
        elif args.action == "prepare":
            if None in (args.scope_directory, args.ca_file, args.authority_file):
                raise Reject("Scope directory, private CA bundle and independent authority public key required")
            prepare(host, release, state, args.scope_directory, args.ca_file, args.authority_file, controlled_fixture=args.controlled_fixture, interval=args.poll_interval_seconds)
        else:
            if args.scope_directory is None: raise Reject("Protected signed scope directory required")
            activate(host, release, state, args.scope_directory)
    print('{"status":"complete","profile":"core-readonly-pilot","production_approved":false}')


if __name__ == "__main__":
    try: main()
    except Reject as error:
        print("Read-only profile: " + str(error), file=sys.stderr)
        raise SystemExit(1)
    except Exception:
        print("Read-only activation failed; preserve protected evidence; offline recovery must verify successfully", file=sys.stderr)
        raise SystemExit(1)
