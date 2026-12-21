"""Source/host/time-bound operational scope. Importable without application startup.

This is a collector-worker profile, never a production release approval.
"""
import hashlib
import ipaddress
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit


def validate_scope(raw, *, commit, tree, machine, now=None):
    now = now or datetime.now(timezone.utc)
    scope = json.loads(raw)
    required = {"format", "purpose", "commit", "tree", "machine", "expires_at",
                "approval_reference", "environment", "poll_interval_seconds", "devices", "uisp_origin", "uisp_address", "ca_sha256", "credentials_sha256"}
    if not isinstance(scope, dict) or set(scope) != required:
        raise ValueError("Exact read-only scope fields required")
    if type(scope["format"]) is not int or scope["format"] != 1 or scope["purpose"] != "core-readonly-pilot":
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
    ids, addresses = set(), set()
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
        ids.add(d["device_id"]); addresses.add(address)
    if scope["uisp_origin"]:
        uri = urlsplit(scope["uisp_origin"])
        if uri.scheme != "https" or uri.username or uri.password or uri.path not in ("", "/") or uri.query or uri.fragment or uri.port not in (None, 443):
            raise ValueError("Exact HTTPS UISP IP origin on443 required")
        address = management_address(scope['uisp_address'])
        if uri.hostname != address: certificate_name(uri.hostname)
        addresses.add(address)
    elif scope['uisp_address']:
        raise ValueError('UISP address without an approved origin is invalid')
    if not addresses:
        raise ValueError("At least one explicitly named collector destination required")
    return scope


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
