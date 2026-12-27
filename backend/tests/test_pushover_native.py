"""Pushover HTTP contract against documented responses; mocked HTTP only."""
from urllib.parse import parse_qs

import httpx
import pytest

from app.core.config import Settings, settings
from app.notifications.pushover_contracts import PushoverConfig
from app.notifications.pushover_transport import NativePushover, PushoverFailure, message

TOKEN, USER, RECEIPT = "a" * 30, "u" * 30, "r" * 30
REQUEST = "647d2300-702c-4b38-8b2f-d56326ae460b"


def config(**changes):
    return {"enabled": True, "recipients": {"noc": {"user_id": None}, "chief": {"user_id": 1}},
            "routes": {"info": "noc", "warning": "noc", "critical": "chief"}, "dashboard_origin": "https://noc.example.invalid",
            "registration_reference": "SYN-PUSHOVER", **changes}


def body(**changes):
    return message(**{"title": "Synthetic", "text": "Synthetic evidence", "priority": 0, "timestamp": 1767614400, **changes})


def client(handler):
    return NativePushover(TOKEN, transport=httpx.MockTransport(handler))


def ok(**values):
    return httpx.Response(200, json={"status": 1, "request": REQUEST, **values}, headers={"X-Limit-App-Remaining": "7496"})


def test_documented_submission_and_emergency_receipt():
    seen = []

    def handle(request):
        seen.append(request)
        return ok(receipt=RECEIPT)

    with client(handle) as c:
        normal = c.send(USER, body())
        emergency = c.send(USER, body(priority=2, retry=60, expire=1800))
    assert normal.receipt is None and normal.remaining == 7496 and emergency.receipt == RECEIPT
    form = parse_qs(seen[1].content.decode())
    assert str(seen[1].url) == "https://api.pushover.net/1/messages.json" and TOKEN not in str(seen[1].url)
    assert form["priority"] == ["2"] and form["retry"] == ["60"] and form["expire"] == ["1800"] and form["user"] == [USER]


@pytest.mark.parametrize("change", [
    {"title": "x" * 251}, {"text": "x" * 1025}, {"text": ""}, {"url": "x" * 513}, {"url_title": "x" * 101}, {"priority": 3},
    {"priority": 2}, {"priority": 1, "retry": 60, "expire": 600}, {"priority": 2, "retry": 29, "expire": 600},
    {"priority": 2, "retry": 60, "expire": 10801}, {"priority": 2, "retry": 30, "expire": 1800},
])
def test_messages_outside_documented_limits_are_never_submitted(change):
    with pytest.raises(ValueError):
        body(**change)


@pytest.mark.parametrize("response,code,rejected", [
    (httpx.Response(400, json={"status": 0, "errors": ["token " + TOKEN + " is invalid"]}), "request_rejected", True),
    (httpx.Response(200, json={"status": 0}), "request_rejected", True),
    (httpx.Response(429, json={"status": 0}, headers={"X-Limit-App-Reset": "1769904000"}), "quota_exhausted", True),
    (httpx.Response(500), "provider_unavailable", False),
    (httpx.Response(302, headers={"Location": "https://example.invalid"}), "provider_unavailable", False),
    (httpx.Response(200, text="<html>"), "invalid_response", False),
    (httpx.Response(200, json={"status": 1}), "invalid_response", False),
    (httpx.Response(200, content=b"x" * 70000), "invalid_response", False),
])
def test_errors_separate_proven_rejection_from_unknown_acceptance(response, code, rejected):
    with client(lambda _: response) as c, pytest.raises(PushoverFailure) as failure:
        c.send(USER, body())
    assert (failure.value.code, failure.value.rejected) == (code, rejected)
    assert TOKEN not in str(failure.value) and (failure.value.reset_at is not None) == (code == "quota_exhausted")


def test_emergency_without_a_receipt_is_not_reported_as_accepted():
    with client(lambda _: ok()) as c, pytest.raises(PushoverFailure, match="invalid_response"):
        c.send(USER, body(priority=2, retry=60, expire=600))


@pytest.mark.parametrize("error,code,rejected", [(httpx.ReadTimeout("x"), "timeout", False), (httpx.ConnectError("x"), "connection_failed", True)])
def test_network_errors(error, code, rejected):
    def fail(_):
        raise error
    with client(fail) as c, pytest.raises(PushoverFailure) as failure:
        c.send(USER, body())
    assert (failure.value.code, failure.value.rejected) == (code, rejected)


def test_receipt_and_cancellation():
    paths = []

    def handle(request):
        paths.append((request.method, request.url.path))
        return ok(acknowledged=1, acknowledged_at=1767614500, acknowledged_by=USER, expired=0, expires_at=1767616200)

    with client(handle) as c:
        status = c.receipt(RECEIPT)
        c.cancel(RECEIPT)
        with pytest.raises(ValueError):
            c.receipt("../messages")
    assert status.acknowledged and status.acknowledged_by == USER and status.acknowledged_at.year == 2026
    assert paths == [("GET", f"/1/receipts/{RECEIPT}.json"), ("POST", f"/1/receipts/{RECEIPT}/cancel.json")]


def test_live_transport_is_impossible_without_independent_authorization(monkeypatch):
    for name in ("pushover_native_transport_enabled", "pushover_native_worker_enabled", "pushover_egress_approved"):
        assert Settings.model_fields[name].default is False
    with pytest.raises(ValueError):
        NativePushover(TOKEN)
    with pytest.raises(ValueError):
        NativePushover(TOKEN, authorized=True)
    monkeypatch.setattr(settings, "pushover_native_transport_enabled", True)
    monkeypatch.setattr(settings, "pushover_egress_approved", True)
    monkeypatch.setattr(settings, "offline_mode", True)
    with pytest.raises(ValueError):
        NativePushover(TOKEN, authorized=True)
    with pytest.raises(ValueError):
        NativePushover(TOKEN, transport=httpx.HTTPTransport())


@pytest.mark.parametrize("change", [
    {"dashboard_origin": "http://noc.example.invalid"}, {"dashboard_origin": "https://user:pw@noc.example.invalid"},
    {"routes": {"info": "noc", "warning": "noc"}}, {"routes": {"info": "noc", "warning": "noc", "critical": "unknown"}},
    {"event_routes": {"not_an_event": "noc"}}, {"recipients": {"a": {"user_id": 1}, "b": {"user_id": 1}}},
    {"critical_priority": 0}, {"retry_seconds": 30, "expire_seconds": 1800}, {"retry_seconds": 600, "expire_seconds": 300},
])
def test_configuration_boundaries(change):
    with pytest.raises(ValueError):
        PushoverConfig(**config(**change))
