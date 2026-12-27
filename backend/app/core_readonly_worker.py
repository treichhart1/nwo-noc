"""Only the existing durable scheduler and UISP reader, no generic task runner.

The web application remains offline. Host activation separately enforces kernel
egress isolation. Credentials decrypt only into this nonroot worker's tmpfs.
"""
import json
import os
from pathlib import Path
import signal
import tempfile
import time

from app.core_readonly_policy import digest, validate_scope


def private(path, maximum=131072):
    import stat
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077 or st.st_size > maximum:
            raise ValueError("Private bounded worker input required")
        return f.read(maximum + 1)


def scope_at(root):
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    raw = private(root / "authorization.json")
    if digest(raw) != os.environ.get("CORE_AUTHORIZATION_SHA256"):
        raise ValueError("Activation scope changed; explicit reactivation required")
    key = load_pem_public_key(private(root / "authority.pem"))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Independent Ed25519 monitoring authority required")
    key.verify(private(root / "authorization.sig"), raw)
    machine = digest(Path("/run/nwo-noc-machine-id").read_bytes().strip())
    scope = validate_scope(raw, commit=os.environ["CORE_SOURCE_COMMIT"],
                           tree=os.environ["CORE_SOURCE_TREE"], machine=machine)
    if digest(private(root / "credentials.enc")) != scope["credentials_sha256"] or digest(private(root / "ca.pem")) != scope["ca_sha256"]:
        raise ValueError("Scope input identity mismatch")
    return scope


def transport_guard():
    """Recheck active authority at each native/HTTP transport operation."""
    if os.environ.get("CORE_SOURCE_COMMIT"):
        from app.integrations.read_only import IntegrationFailure
        try:
            scope_at(Path("/run/nwo-noc-core"))
        except Exception:
            raise IntegrationFailure("disabled") from None


def configure(root, temp, scope):
    from cryptography.fernet import Fernet
    secrets = json.loads(Fernet(private(Path("/run/nwo-noc-keys/notifications"), 256)).decrypt(private(root / "credentials.enc")))
    if set(secrets) != {"mikrotik", "uisp_token"} or set(secrets["mikrotik"]) != {str(d["device_id"]) for d in scope["devices"]}:
        raise ValueError("Credentials must match exact approved inventory")
    configs = []
    for d in scope["devices"]:
        credential = secrets["mikrotik"][str(d["device_id"])]
        target = temp / (str(d["device_id"]) + ".json")
        target.write_text(json.dumps(credential)); target.chmod(0o400)
        value = {"enabled": True, "admin_approved": True, "device_id": d["device_id"],
                 "address": d["address"], "allowed_addresses": [d["address"]],
                 "ca_file": str(root / "ca.pem"), "credentials_file": str(target),
                 "tls_server_name": d.get("tls_server_name"),
                 "collect_ospf": d["collect_ospf"], "advanced_groups": ["router"] if d["advanced_router"] else []}
        configs.append(value)
    registry = temp / "registry.json"
    registry.write_text(json.dumps({"format": 1, "devices": configs})); registry.chmod(0o400)
    # Never accept ambient provider/job activation from a shared env file.
    from app.core.config import Settings
    fields = Settings.model_fields
    for field in fields:
        if (field.endswith("_enabled") or field.endswith("_approved")) and field != 'customer_pii_encryption_enabled':
            os.environ[field.upper()] = "false"
    os.environ.update(OFFLINE_MODE="false", INTEGRATIONS_ADMIN_APPROVED="true",
                      RF_SCHEDULER_ENABLED="true", RF_SCHEDULER_CONCURRENCY="8",
                      RF_SCHEDULER_BATCH_SIZE="32", MIKROTIK_ENABLED=str(bool(configs)).lower(),
                      MIKROTIK_NATIVE_REGISTRY_FILE=str(registry) if configs else "",
                      MIKROTIK_NATIVE_CONFIG_FILE="", MIKROTIK_DEVICE_ID="",
                      MIKROTIK_SYNC_INTERVAL_SECONDS=str(scope["poll_interval_seconds"]),
                      UISP_SYNC_INTERVAL_SECONDS=str(scope["poll_interval_seconds"]),
                      RF_COLLECTION_MIN_INTERVAL_SECONDS=str(scope["poll_interval_seconds"]),
                      MIKROTIK_BASE_URL="", MIKROTIK_USERNAME="", MIKROTIK_PASSWORD="",
                      UISP_ENABLED=str(bool(scope["uisp_origin"])).lower(),
                      UISP_BASE_URL=scope["uisp_origin"], UISP_ALLOWED_ORIGINS=scope["uisp_origin"],
                      UISP_TOKEN="", UISP_TOKEN_FILE="", RF_COLLECTION_ENABLED=str(bool(scope["uisp_origin"])).lower(),
                      RF_SCHEDULER_MANIFEST_FILE="", TOWER_HEALTH_ENABLED="true", DOWN_DETECTOR_ENABLED="true", SSL_CERT_FILE=str(root / "ca.pem"),
                      HTTP_PROXY="", HTTPS_PROXY="", ALL_PROXY="", NO_PROXY="*")
    # Empty optional integer env values are rejected: omit rather than stringify None.
    os.environ.pop("MIKROTIK_DEVICE_ID", None)
    for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        os.environ.pop(name, None)
    if scope["uisp_origin"]:
        token = secrets["uisp_token"]
        if not isinstance(token, str) or not 1 <= len(token) <= 4096 or any(ord(c) < 32 for c in token):
            raise ValueError("Bounded UISP token required")
        target = temp / "uisp-token"; target.write_text(token); target.chmod(0o400)
        os.environ["UISP_TOKEN_FILE"] = str(target)
    configured = Settings(_env_file=None)
    import app.core.config as module
    module.settings = configured
    from app.integrations.mikrotik_registry import NativeRegistry
    from app.integrations.mikrotik_native import NativeCredentials
    if configs:
        NativeRegistry.model_validate({"format": 1, "devices": configs})
    for value in secrets["mikrotik"].values():
        NativeCredentials.model_validate(value).validate_values()
    return configured


class RecordedHealthTasks:
    """One bounded executor; retain each existing processor's configured cadence."""
    def __init__(self, pool, *, tower, detector, tower_interval, detector_interval):
        self.pool = pool
        self.functions = {"tower": tower, "detector": detector}
        self.intervals = {"tower": tower_interval, "detector": detector_interval}
        self.last = {name: float('-inf') for name in self.functions}
        self.pending = None

    def one(self, names):
        result = {}
        for name in names:
            try:
                self.functions[name]()
                result[name] = "complete"
            except Exception:
                # A malformed recorded observation must not starve the other
                # processor. Durable records remain for its next bounded retry.
                result[name] = "retry"
                print(json.dumps({"status": "recorded_health_retry", "processor": name, "read_only": True}), flush=True)
        return result

    def tick(self, now):
        if self.pending is not None and not self.pending.done(): return
        if self.pending is not None:
            self.pending.result()
            self.pending = None
        due = tuple(name for name in self.functions if now-self.last[name] >= self.intervals[name])
        if due:
            self.pending = self.pool.submit(self.one, due)
            for name in due: self.last[name] = now


def main():
    os.umask(0o077)
    root = Path("/run/nwo-noc-core")
    scope = scope_at(root)
    with tempfile.TemporaryDirectory(prefix="core-readonly-", dir="/tmp") as folder:
        config = configure(root, Path(folder), scope)
        # config.py is initialized offline before decrypting. Replace its singleton
        # before importing any module that binds that singleton.
        import app.core.config as module
        module.settings = config
        from app.services.monitoring_scheduler import Runner
        from app.services.worker_runtime import Runtime, LegacyTasks
        from app.integrations.uisp import sync_uisp
        from app.services.integration_interlock import disabled
        runtime, legacy = Runtime(), LegacyTasks()
        from app.models.entities import AuditLog
        from app.core.database import SessionLocal
        from app.models.entities import Device
        from sqlalchemy import select
        with SessionLocal() as db:
            rows = {d.id: d for d in db.scalars(select(Device).where(Device.id.in_([d["device_id"] for d in scope["devices"]])))}
            if any(d["device_id"] not in rows or not rows[d["device_id"]].enabled or not rows[d["device_id"]].authorized
                   or rows[d["device_id"]].ip_address != d["address"] or (rows[d["device_id"]].vendor or "").casefold() != "mikrotik"
                   for d in scope["devices"]):
                raise ValueError("Existing authorized inventory must match exact approved scope")
            db.add(AuditLog(action="monitoring.core_profile_authorized", entity_type="monitoring_worker", entity_id=runtime.id,
                            details={"environment": scope["environment"], "expires_at": scope["expires_at"],
                                     "native_devices": len(scope["devices"]), "uisp": bool(scope["uisp_origin"]),
                                     "read_only": True, "production_authorized": False}))
            db.commit()
        runner = Runner(runtime.id)
        from concurrent.futures import ThreadPoolExecutor
        from app.tower_health.worker import tick as tower_tick
        from app.down_detector.worker import tick as detector_tick
        local_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="core-recorded-health")
        recorded_health = RecordedHealthTasks(local_pool, tower=tower_tick, detector=detector_tick,
            tower_interval=config.tower_health_interval_seconds, detector_interval=config.down_detector_interval_seconds)
        stopped = False
        def stop(*_):
            nonlocal stopped
            stopped = True
        signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
        last = 0.0
        def uisp_with_evidence(db):
            return sync_uisp(db, evaluate_alerts=True)
        try:
            while not stopped:
                scope_at(root)  # Expiry/revocation checked every tick; no trusted cache.
                if disabled():
                    break
                runtime.heartbeat(phase="core_readonly_fixture" if scope["environment"] == "controlled-fixture" else "core_readonly_pilot")
                runner.tick()
                now = time.monotonic()
                if config.uisp_enabled and now - last >= max(60, config.uisp_sync_interval_seconds):
                    if legacy.submit("uisp", uisp_with_evidence): last = now
                recorded_health.tick(now)
                time.sleep(.5)
        finally:
            runner.close()
            legacy.close()
            local_pool.shutdown(wait=True)
            # Existing task pool bounded; no communications/planning/probe jobs started.


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print('{"status":"stopped","reason":"scope_or_collector_validation_failed","read_only":true}', flush=True)
        raise SystemExit(1)
