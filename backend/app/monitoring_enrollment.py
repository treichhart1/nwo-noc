"""Offline host tool for standard SNMP and ICMP enrollment files.

``check`` validates a private configuration file and says whether this host would
currently allow it. ``seal`` reads one device's credentials as JSON on standard
input and writes them encrypted with the host credential key. Neither command opens
a network connection, touches the database, or prints an address or a credential.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from app.core.config import settings
from app.integrations.icmp_reachability import ReachabilityConfig
from app.integrations.radio_snmp import IntegrationFailure, SNMPCredentials
from app.integrations.standard_snmp import StandardConfig, V2cCredentials
from app.notifications.secrets import seal
from app.radio_poll import private_json


def check(kind, path):
    model = StandardConfig if kind == "snmp" else ReachabilityConfig
    config = model.model_validate(private_json(path))
    switches = {
        "host_kind_enabled": settings.snmp_standard_enabled if kind == "snmp" else settings.reachability_icmp_enabled,
        "administrator_approved": settings.integrations_admin_approved,
        "offline_mode": settings.offline_mode,
        "scheduler_enabled": settings.rf_scheduler_enabled,
    }
    try:
        config.validate_connection()
        refusal = None
    except IntegrationFailure as error:
        refusal = error.code
    out = {"valid": True, "kind": kind, "device_id": config.device_id, "device_enabled": config.enabled,
           "device_approved": config.admin_approved, "host": switches, "refused_now": refusal,
           "minimum_interval_seconds": config.min_interval_seconds}
    if kind == "snmp":
        out |= {"version": config.version, "profile": config.profile, "interfaces": len(config.interfaces),
                "sensors": len(config.sensors), "ups": config.ups is not None,
                "routing_neighbors": len(config.bgp_peers) + len(config.ospf_neighbors)}
        if config.version == "v2c":
            out["security_warning"] = "SNMPv2c sends the community string and readings unencrypted"
    return out


def store(version, output, stream):
    model = SNMPCredentials if version == "v3" else V2cCredentials
    raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("Bounded credential input required")
    value = json.loads(raw)
    model.model_validate(value)
    target = Path(output)
    if not target.is_absolute():
        raise ValueError("Absolute private output path required")
    sealed = seal(settings.notifications_vault_key_file, json.dumps(value))
    # Exclusive creation: an existing credential is never replaced silently.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump({"sealed": sealed}, handle)
    return {"stored": True, "version": version, "encrypted": True}


def main(argv=None, stream=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    one = actions.add_parser("check")
    one.add_argument("--kind", choices=("snmp", "reachability"), required=True)
    one.add_argument("--config", required=True)
    two = actions.add_parser("seal")
    two.add_argument("--version", choices=("v3", "v2c"), required=True)
    two.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        result = check(args.kind, args.config) if args.action == "check" else store(args.version, args.output, stream or sys.stdin)
    except FileExistsError:
        result = {"error": "The output file exists; remove or rename it first"}
    except (ValueError, OSError, IntegrationFailure):
        # Validation text can quote the input, so only the fact of refusal is shown.
        result = {"error": "Rejected: the input, file ownership or permissions, or encryption key is not acceptable"}
    print(json.dumps(result))
    return int("error" in result)


if __name__ == "__main__":
    raise SystemExit(main())
