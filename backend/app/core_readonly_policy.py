"""Source/host/time-bound operational scope. Importable without application startup.

This is a collector-worker profile, never a production release approval.
"""
import hashlib
import ipaddress
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit


# Format 2 adds the collectors below. Format 1 keeps its exact original meaning.
MAX_SCOPE_BYTES = 524288
KINDS = {"snmp", "reachability", "radio", "microwave"}
OPERATIONS = {"uisp": {"inventory"}, "libreqos": {"telemetry"},
              "powercode": {"synchronize", "tickets", "customer_equipment"}}
# Devices polled one by one; the scheduler applies the same limit (RF_SCHEDULER_MAX_DEVICES).
MAX_POLLED_DEVICES = 500
SOURCES = {"uisp": 8, "libreqos": 10, "powercode": 1}
# Set only from the signed fields, never from an enrollment document.
SCOPE_OWNED = {"enabled", "admin_approved", "address", "allowed_addresses", "device_id", "credentials_file"}
SECRET_FIELDS = {"community", "password", "username", "auth_key", "priv_key", "token", "api_key", "secret", "credential"}


def validate_scope(raw, *, commit, tree, machine, now=None):
    now = now or datetime.now(timezone.utc)
    if len(raw) > MAX_SCOPE_BYTES:
        raise ValueError("Bounded authorization required")
    scope = json.loads(raw)
    required = {"format", "purpose", "commit", "tree", "machine", "expires_at",
                "approval_reference", "environment", "poll_interval_seconds", "devices", "uisp_origin", "uisp_address", "ca_sha256", "credentials_sha256"}
    if not isinstance(scope, dict) or type(scope.get("format")) is not int or scope["format"] not in (1, 2):
        raise ValueError("Exact read-only scope format required")
    if set(scope) != required | ({"collectors"} if scope["format"] == 2 else set()):
        raise ValueError("Exact read-only scope fields required")
    if scope["purpose"] != "core-readonly-pilot":
        raise ValueError("Read-only pilot purpose required")
    if scope["environment"] not in {"controlled-fixture", "authorized-pilot"}:
        raise ValueError("Explicit controlled-fixture or authorized-pilot boundary required")
    if (scope["commit"], scope["tree"], scope["machine"]) != (commit, tree, machine):
        raise ValueError("Scope does not match installed source and host")
    if any(not isinstance(scope[k], str) or not re.fullmatch(r"[0-9a-f]{64}", scope[k])
           for k in ("machine", "ca_sha256", "credentials_sha256")):
        raise ValueError("Host, trust and ciphertext identities required")
    if not isinstance(scope["approval_reference"], str) or "REPLACE" in scope["approval_reference"] or not re.fullmatch(r"[A-Za-z0-9_.:/ -]{3,160}", scope["approval_reference"]):
        raise ValueError("Explicit approval reference required")
    expiry = datetime.fromisoformat(scope["expires_at"])
    if expiry.tzinfo is None or not 0 < (expiry - now).total_seconds() <= 7 * 86400:
        raise ValueError("Scope expired or exceeds seven-day pilot limit")
    if type(scope["poll_interval_seconds"]) is not int or not 60 <= scope["poll_interval_seconds"] <= 86400:
        raise ValueError("Bounded polling interval of at least60seconds required")
    devices = scope["devices"]
    if not isinstance(devices, list) or len(devices) > 256:
        raise ValueError("Bounded named inventory required")
    ids, addresses, owners = set(), set(), {}
    for d in devices:
        required_device = {"device_id", "address", "collect_ospf", "advanced_router"}
        if not isinstance(d, dict) or not required_device <= set(d) or set(d) - (required_device | {"tls_server_name"}):
            raise ValueError("Exact per-device read-only enrollment required")
        if type(d["device_id"]) is not int or d["device_id"] < 1 or d["device_id"] in ids:
            raise ValueError("Unique canonical device IDs required")
        if type(d["collect_ospf"]) is not bool or type(d["advanced_router"]) is not bool:
            raise ValueError("Explicit read capabilities required")
        address = management_address(d["address"])
        if d.get('tls_server_name') is not None: certificate_name(d['tls_server_name'])
        if address in addresses:
            raise ValueError("Ambiguous management address")
        ids.add(d["device_id"]); addresses.add(address); owners[d["device_id"]] = address
    if scope["uisp_origin"]:
        uri = urlsplit(scope["uisp_origin"])
        if uri.scheme != "https" or uri.username or uri.password or uri.path not in ("", "/") or uri.query or uri.fragment or uri.port not in (None, 443):
            raise ValueError("Exact HTTPS UISP IP origin on443 required")
        address = management_address(scope['uisp_address'])
        if uri.hostname != address: certificate_name(uri.hostname)
        addresses.add(address)
    elif scope['uisp_address']:
        raise ValueError('UISP address without an approved origin is invalid')
    if scope["format"] == 2:
        addresses |= validate_collectors(scope, owners)
    if not addresses:
        raise ValueError("At least one explicitly named collector destination required")
    return scope


def validate_collectors(scope, owners):
    """Named devices and exact HTTPS sources. Returns their approved addresses."""
    value = scope["collectors"]
    if not isinstance(value, dict) or set(value) != {"enrolled", "sources", "snmpv2c_approved"}:
        raise ValueError("Exact collector fields required")
    enrolled, sources = value["enrolled"], value["sources"]
    if type(value["snmpv2c_approved"]) is not bool or not isinstance(enrolled, list) or not isinstance(sources, list):
        raise ValueError("Explicit collector approvals required")
    if len(enrolled) + len(owners) > 1000:
        raise ValueError("Bounded named inventory required")
    addresses, jobs, legacy, labels = set(), set(), [], set()
    for entry in enrolled:
        if not isinstance(entry, dict) or set(entry) != {"kind", "device_id", "address", "interval_seconds", "credential", "config"}:
            raise ValueError("Exact enrolled collector fields required")
        kind, ident, config, label = entry["kind"], entry["device_id"], entry["config"], entry["credential"]
        if kind not in KINDS or type(ident) is not int or ident < 1 or (kind, ident) in jobs:
            raise ValueError("One explicit collector per kind and canonical device required")
        address = management_address(entry["address"])
        if owners.setdefault(ident, address) != address:
            raise ValueError("One management address per canonical device required")
        if type(entry["interval_seconds"]) is not int or not 60 <= entry["interval_seconds"] <= 86400:
            raise ValueError("Bounded polling interval of at least60seconds required")
        if not isinstance(config, dict) or set(config) & SCOPE_OWNED or secret_field(config):
            raise ValueError("Enrollment documents carry no destination, approval or credential")
        if (kind == "reachability") != (label is None) or label is not None and not (
                isinstance(label, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", label)):
            raise ValueError("Named credential required for SNMP; reachability has none")
        if kind == "snmp" and config.get("version", "v3") != "v3":
            legacy.append(label); validate_legacy(value, entry)
        else:
            labels.add(label)
        jobs.add((kind, ident)); addresses.add(address)
    # A cleartext community is never shared with another device or an SNMPv3 user.
    if len(set(legacy)) != len(legacy) or set(legacy) & labels:
        raise ValueError("Each SNMPv2c exception requires its own credential")
    if value["snmpv2c_approved"] and not legacy:
        raise ValueError("SNMPv2c approval without a named exception is invalid")
    if len(owners) > MAX_POLLED_DEVICES:
        raise ValueError("More devices than this host is approved to poll one by one")
    if len(set(owners.values())) != len(owners):
        raise ValueError("Ambiguous management address")
    return addresses | validate_sources(scope, sources)


def validate_legacy(value, entry):
    grant = entry["config"].get("legacy_v2c")
    if entry["config"]["version"] != "v2c" or not value["snmpv2c_approved"] or not isinstance(grant, dict):
        raise ValueError("SNMPv2c requires its separate approval and a per-device exception")
    if (grant.get("device_id"), grant.get("address")) != (entry["device_id"], entry["address"]):
        raise ValueError("SNMPv2c exception names another device")
    if datetime.fromisoformat(grant["expires_at"]).tzinfo is None:
        raise ValueError("SNMPv2c exception requires an expiry with a time zone")


def validate_sources(scope, sources):
    seen, names, addresses = {scope["uisp_origin"].rstrip("/")} - {""}, {}, set()
    if scope["uisp_origin"]:
        names[urlsplit(scope["uisp_origin"]).hostname] = scope["uisp_address"]
    count = dict.fromkeys(SOURCES, 0)
    for source in sources:
        if not isinstance(source, dict) or set(source) != {"provider", "origin", "address", "operations"} or source["provider"] not in SOURCES:
            raise ValueError("Exact named source fields required")
        provider, operations = source["provider"], source["operations"]
        count[provider] += 1
        if (not isinstance(operations, list) or not operations or any(not isinstance(o, str) for o in operations)
                or len(set(operations)) != len(operations) or not set(operations) <= OPERATIONS[provider]):
            raise ValueError("Explicit supported read operations required")
        uri = urlsplit(source["origin"])
        name = uri.hostname
        if source["origin"] != "https://" + str(name) + ("" if uri.port in (None, 443) else ":" + str(uri.port)):
            raise ValueError("Exact canonical HTTPS origin required")
        address = management_address(source["address"])
        if name != address: certificate_name(name)
        if names.setdefault(name, address) != address or source["origin"] in seen:
            raise ValueError("Ambiguous source origin or address")
        seen.add(source["origin"]); addresses.add(address)
    if any(count[k] > SOURCES[k] for k in SOURCES):
        raise ValueError("Too many named sources")
    return addresses


def secret_field(value):
    if isinstance(value, dict):
        return any(str(k).casefold() in SECRET_FIELDS or secret_field(v) for k, v in value.items())
    return isinstance(value, list) and any(secret_field(v) for v in value)


def collectors(scope):
    """The format 2 additions, or empty ones for a format 1 authorization."""
    return scope.get("collectors") or {"enrolled": [], "sources": [], "snmpv2c_approved": False}


def origins(scope, provider):
    return [s["origin"] for s in collectors(scope)["sources"] if s["provider"] == provider]


def management_address(value):
    address = ipaddress.ip_address(value)
    if (address.version != 4 or str(address) != value or address.is_loopback or address.is_link_local
            or address.is_multicast or address.is_unspecified or int(address) == 0xffffffff):
        raise ValueError("Exact unicast management IPv4 address required")
    return str(address)


def certificate_name(value):
    if not isinstance(value,str) or len(value)>253 or re.fullmatch(r'[0-9.]+',value) or not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+',value):
        raise ValueError('Canonical certificate DNS name required')
    try: ipaddress.ip_address(value)
    except ValueError: return value
    raise ValueError('Certificate IP must match the approved management address')


def digest(data):
    return hashlib.sha256(data).hexdigest()
