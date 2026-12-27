"""Owner-verified V26.12.18 read transport, not provisioning authorization.

The installed V26.12.18 OpenAPI export bounds the permitted operations.
This transport alone does not certify synchronization or live acceptance. Only the six explicitly supplied GET operations are
permitted here. No credentials or upstream error/body text leave this module.
"""

from datetime import datetime, timezone
import base64
import ipaddress
import re
import ssl

import httpx
from pydantic import SecretStr

from app.integrations.read_only import (
    IntegrationFailure, POWERCODE_READ_PATHS, ReadClient, ReadPolicy, origin, secret,
)

PROFILE = "powercode_26_12_18_v2"


def version2_authorization(value):
    """Installed behavior: base64(API_KEY), deliberately NOT Basic(API_KEY:)."""
    if not isinstance(value, (str, SecretStr)):
        raise IntegrationFailure("configuration_invalid")
    value = secret(value)
    if not value or len(value) > 3000 or any(not 33 <= ord(c) <= 126 for c in value):
        raise IntegrationFailure("configuration_invalid")
    return "Basic " + base64.b64encode(value.encode("ascii")).decode("ascii")


def validate_parameters(path, params):
    params = params or {}
    if not isinstance(params, dict) or path not in POWERCODE_READ_PATHS:
        raise IntegrationFailure("operation_denied")
    if path in {"/uapi/customer/byStatus", "/uapi/customer/customers"}:
        valid = params == {"status": "Active"}
    elif path == "/uapi/customer/equipment/equipment":
        value = params.get("customerID")
        valid = set(params) == {"customerID"} and not isinstance(value, bool) and (
            isinstance(value, int) and 1 <= value <= 2**63 - 1
            or isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,17}", value) is not None
        )
    elif path == "/uapi/tickets/tickets":
        valid = {"_page", "_pageSize"} <= set(params) <= {"_page", "_pageSize", "_orderBy", "updatedSince"}
        valid = valid and all(
            isinstance(params[k], int) and not isinstance(params[k], bool)
            and 1 <= params[k] <= (100 if k == "_pageSize" else 1000)
            for k in ("_page", "_pageSize")
        )
        valid = valid and params.get("_orderBy", "TicketID ASC") == "TicketID ASC"
        if "updatedSince" in params:
            timestamp = params["updatedSince"]
            valid = valid and isinstance(timestamp, str) and re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", timestamp
            ) is not None
            if valid:
                try:
                    datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    valid = False
    else:
        valid = not params
    # Server-local timestamps: synchronization must supply a reviewed timezone.
    if not valid:
        raise IntegrationFailure("operation_denied")


def private_address(value, approved):
    try:
        if not isinstance(value, str) or "%" in value:
            raise ValueError()
        address = ipaddress.ip_address(value)
        allowed = {ipaddress.ip_address(v) for v in approved}
        if address not in allowed or not address.is_private or any((
            address.is_loopback, address.is_link_local, address.is_multicast,
            address.is_unspecified, address.is_reserved,
        )):
            raise ValueError()
        return str(address)
    except (ValueError, TypeError):
        raise IntegrationFailure("endpoint_denied") from None


class PinnedHTTPS(httpx.BaseTransport):
    """Connect only to the approved IP; preserve DNS Host, TLS name and SNI.

    httpcore's sni_hostname request extension controls both SNI and
    certificate hostname checking. The URL passed to its pool has a literal IP,
    so no DNS lookup or public/private fallback is possible.
    """

    def __init__(self, endpoint, address, approved_addresses, *, tls_context=None):
        self.endpoint = origin(endpoint)
        url = httpx.URL(self.endpoint)
        try:
            ipaddress.ip_address(url.host)
        except ValueError:
            pass
        else:
            raise IntegrationFailure("configuration_invalid")
        self.hostname, self.port = url.host, url.port or 443
        self.address = private_address(address, approved_addresses)
        context = tls_context or ssl.create_default_context()
        if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname:
            raise IntegrationFailure("configuration_invalid")
        context.minimum_version = max(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.context = context
        self.inner = httpx.HTTPTransport(
            verify=context, trust_env=False, retries=0,
            limits=httpx.Limits(max_connections=1, max_keepalive_connections=1),
        )

    def handle_request(self, request):
        if self.context.verify_mode != ssl.CERT_REQUIRED or not self.context.check_hostname or self.context.minimum_version < ssl.TLSVersion.TLSv1_2:
            raise IntegrationFailure("configuration_invalid")
        expected_host = self.hostname + (f":{self.port}" if self.port != 443 else "")
        if origin(str(request.url.copy_with(path="/", query=None, fragment=None))) != self.endpoint or request.headers.get("host") != expected_host:
            raise IntegrationFailure("endpoint_denied")
        if request.method != "GET" or request.url.path not in POWERCODE_READ_PATHS:
            raise IntegrationFailure("operation_denied")
        if request.url.raw_path.split(b"?", 1)[0] != request.url.path.encode("ascii"):
            raise IntegrationFailure("operation_denied")
        pairs = request.url.params.multi_items()
        params = dict(pairs)
        if len(params) != len(pairs):
            raise IntegrationFailure("operation_denied")
        for key in ("_page", "_pageSize"):
            if key in params and re.fullmatch(r"[1-9][0-9]{0,5}", params[key]):
                params[key] = int(params[key])
        validate_parameters(request.url.path, params)
        extensions = {**request.extensions, "sni_hostname": self.hostname}
        pinned = httpx.Request(
            request.method, request.url.copy_with(host=self.address),
            headers=request.headers, stream=request.stream, extensions=extensions,
        )
        return self.inner.handle_request(pinned)

    def close(self):
        self.inner.close()


class PowercodeReader(ReadClient):
    """Shared exact-origin limits, interlocks, retry and cancellation machinery."""

    def __init__(self, policy: ReadPolicy, api_key, *, address, approved_addresses,
                 transport=None, tls_context=None, max_requests=32, **kwargs):
        if policy.paths != POWERCODE_READ_PATHS:
            raise IntegrationFailure("operation_denied")
        if policy.enabled is not True or policy.admin_approved is not True:
            raise IntegrationFailure("disabled")
        policy.validate()
        if isinstance(max_requests, bool) or not isinstance(max_requests, int) or not 1 <= max_requests <= 50:
            raise IntegrationFailure("configuration_invalid")
        private_address(address, approved_addresses)
        authorization = version2_authorization(api_key)
        if transport is not None and not isinstance(transport, httpx.MockTransport):
            raise IntegrationFailure("configuration_invalid")
        pinned = transport or PinnedHTTPS(
            policy.base_url, address, approved_addresses, tls_context=tls_context
        )
        super().__init__(policy, headers={"Authorization": authorization},
                         transport=pinned, **kwargs)
        self.max_requests, self.request_count = max_requests, 0
        self.endpoint_status = {}
        self.evidence_kind = 'fixture' if isinstance(transport, httpx.MockTransport) else 'native_read'

    def request(self, path, *, method="GET", params=None):
        with self.lock:
            if self.request_count >= self.max_requests:
                raise IntegrationFailure("limit_exceeded")
            self.request_count += 1
        return super().request(path, method=method, params=params)

    def payload(self, path, *, params=None):
        try:
            value = self._payload(path, params=params)
        except IntegrationFailure as exc:
            self.endpoint_status[path] = {'status': 'failed', 'error': exc.code,
                'at': datetime.now(timezone.utc).isoformat()}
            raise
        self.endpoint_status[path] = {'status': 'accepted', 'error': None,
            'at': datetime.now(timezone.utc).isoformat()}
        return value

    def _payload(self, path, *, params=None):
        value, _ = self.request(path, params=params)
        if self.authorization_check is not None:
            self.authorization_check()
        from app.services.integration_interlock import disabled
        if disabled():
            raise IntegrationFailure("disabled")
        if not isinstance(value, dict) or not isinstance(value.get("Success"), bool):
            raise IntegrationFailure("invalid_response")
        if value["Success"] is not True or value.get("Error") not in (None, {}, [], ""):
            raise IntegrationFailure("provider_application_failed")
        if "Response" not in value:
            raise IntegrationFailure("invalid_response")
        return value["Response"]
