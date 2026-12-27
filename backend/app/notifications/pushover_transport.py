"""Pushover HTTP contract: https://pushover.net/api and /api/receipts.

Submission, receipt lookup and cancellation only. No implicit retry: Pushover
offers no idempotency key, so an unanswered submission stays unknown.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
import httpx
from app.core.config import settings

ORIGIN = "https://api.pushover.net/1/"
KEY = r"[A-Za-z0-9]{30}"
LIMITS = {"message": 1024, "title": 250, "url": 512, "url_title": 100}
MAX_BYTES = 65536


class PushoverFailure(RuntimeError):
    """rejected: Pushover proved it did not accept the message."""

    def __init__(self, code="unknown_acceptance", *, rejected=False, reset_at=None):
        self.code, self.rejected, self.reset_at = code, bool(rejected), reset_at
        super().__init__(code)


@dataclass(frozen=True)
class Submission:
    request: str
    receipt: str | None
    remaining: int | None


@dataclass(frozen=True)
class ReceiptStatus:
    acknowledged: bool
    acknowledged_at: datetime | None
    acknowledged_by: str | None
    expired: bool
    expires_at: datetime | None


def moment(value):
    if type(value) is not int or not 0 < value < 32503680000:
        return None
    return datetime.fromtimestamp(value, timezone.utc)


def header(response, name):
    value = response.headers.get(name, "")
    return int(value) if value.isdigit() and len(value) < 12 else None


def message(*, title, text, priority, timestamp, url=None, url_title=None, retry=None, expire=None, sound=None):
    """Validate against the documented limits before anything is submitted."""
    body = {"title": title, "message": text, "priority": priority, "timestamp": timestamp, "url": url, "url_title": url_title}
    if priority not in {-2, -1, 0, 1, 2} or not text or any(len(body[k] or "") > n for k, n in LIMITS.items()):
        raise ValueError("Pushover message outside documented limits")
    if (priority == 2) != (retry is not None and expire is not None):
        raise ValueError("Only emergency priority carries retry and expiry")
    if priority == 2:
        # Documented: retry of at least 30 s, expiry of at most 3 h, 50 retries.
        if not 30 <= retry <= 10800 or not retry <= expire <= 10800 or expire / retry > 50:
            raise ValueError("Emergency retry or expiry outside documented limits")
        body |= {"retry": retry, "expire": expire}
    if sound:
        body["sound"] = sound
    return {k: v for k, v in body.items() if v is not None}


class NativePushover:
    def __init__(self, token, *, transport=None, authorized=False):
        if transport is not None and not isinstance(transport, httpx.MockTransport):
            raise ValueError("Only an explicit MockTransport may be injected")
        if transport is None and (
            not authorized
            or not settings.pushover_native_transport_enabled
            or not settings.pushover_egress_approved
            or settings.offline_mode
        ):
            raise ValueError("Native Pushover host authorization required")
        if not re.fullmatch(KEY, token or ""):
            raise ValueError("Application token required")
        self._token = token
        # One connection, reused: Pushover asks for at most two and keep-alive.
        self._client = httpx.Client(
            transport=transport, verify=True, follow_redirects=False, trust_env=False,
            timeout=httpx.Timeout(10, connect=5), limits=httpx.Limits(max_connections=1),
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._client.close()

    def _call(self, method, path, *, data=None, params=None):
        try:
            with self._client.stream(method, ORIGIN + path, data=data, params=params) as r:
                raw = bytearray()
                for part in r.iter_bytes():
                    raw.extend(part)
                    if len(raw) > MAX_BYTES:
                        raise PushoverFailure("invalid_response")
                if r.status_code == 429:
                    raise PushoverFailure("quota_exhausted", rejected=True, reset_at=moment(header(r, "X-Limit-App-Reset")))
                try:
                    value = json.loads(raw)
                except ValueError:
                    value = None
                if 400 <= r.status_code < 500:
                    raise PushoverFailure("not_found" if r.status_code == 404 else "request_rejected", rejected=True)
                if r.status_code != 200:
                    raise PushoverFailure("provider_unavailable")
                if not isinstance(value, dict):
                    raise PushoverFailure("invalid_response")
                if value.get("status") != 1:
                    # Provider text can echo keys; it is never stored or logged.
                    raise PushoverFailure("request_rejected", rejected=True)
                return value, header(r, "X-Limit-App-Remaining")
        except PushoverFailure:
            raise
        except httpx.ConnectError:
            raise PushoverFailure("connection_failed", rejected=True) from None
        except httpx.TimeoutException:
            raise PushoverFailure("timeout") from None
        except (httpx.HTTPError, ValueError):
            raise PushoverFailure() from None

    def send(self, user_key, body):
        if not re.fullmatch(KEY, user_key or ""):
            raise ValueError("Approved recipient key required")
        value, remaining = self._call("POST", "messages.json", data=body | {"token": self._token, "user": user_key})
        request, receipt = value.get("request"), value.get("receipt")
        if not isinstance(request, str) or not re.fullmatch(r"[A-Za-z0-9-]{8,64}", request):
            raise PushoverFailure("invalid_response")
        if body["priority"] == 2 and (not isinstance(receipt, str) or not re.fullmatch(KEY, receipt)):
            raise PushoverFailure("invalid_response")
        return Submission(request, receipt if body["priority"] == 2 else None, remaining)

    def receipt(self, receipt):
        self._receipt(receipt)
        value, _ = self._call("GET", f"receipts/{receipt}.json", params={"token": self._token})
        by = value.get("acknowledged_by")
        return ReceiptStatus(
            value.get("acknowledged") == 1, moment(value.get("acknowledged_at")),
            by if isinstance(by, str) and re.fullmatch(KEY, by) else None,
            value.get("expired") == 1, moment(value.get("expires_at")))

    def cancel(self, receipt):
        self._receipt(receipt)
        self._call("POST", f"receipts/{receipt}/cancel.json", data={"token": self._token})

    @staticmethod
    def _receipt(value):
        if not re.fullmatch(KEY, value or ""):
            raise ValueError("Recorded receipt required")
