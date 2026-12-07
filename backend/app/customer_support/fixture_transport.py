"""Explicit isolated HTTP fixture. No socket or real provider credentials used."""

from uuid import uuid4
import httpx
from app.core.config import settings
from app.signup.providers import isolated


def transports():
    if not settings.customer_support_delivery_fixture or not isolated():
        raise ValueError("Offline synthetic fixture authorization required")

    def response(request):
        if request.url.host == "api.twilio.com":
            from urllib.parse import parse_qs

            value = parse_qs(request.content.decode())
            return httpx.Response(
                201,
                json={
                    "sid": "SM" + uuid4().hex,
                    "status": "queued",
                    "account_sid": "AC" + "1" * 32,
                    "messaging_service_sid": value["MessagingServiceSid"][0],
                    "from": value["From"][0],
                    "to": value["To"][0],
                },
            )
        if request.url.host == "api.telnyx.com":
            value = __import__("json").loads(request.content)
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": str(uuid4()),
                        "organization_id": "10000000-0000-4000-8000-000000000001",
                        "messaging_profile_id": value["messaging_profile_id"],
                        "from": {"phone_number": value["from"]},
                        "to": [{"phone_number": value["to"], "status": "queued"}],
                    }
                },
            )
        if request.url.host == "api.sendgrid.com":
            return httpx.Response(
                202, headers={"X-Message-Id": "synthetic-" + uuid4().hex}
            )
        raise ValueError("Unexpected fixture endpoint")

    return {
        name: httpx.MockTransport(response) for name in ["twilio", "telnyx", "sendgrid"]
    }


def language_provider(model):
    if not settings.customer_support_delivery_fixture or not isolated():
        raise ValueError("Isolated language fixture required")
    from .natural import LanguageProvider

    def response(request):
        value = __import__("json").loads(request.content)
        choices = __import__("json").loads(value["messages"][0]["content"])["choices"]
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": __import__("json").dumps({"id": choices[0]["id"]})
                }
            },
        )

    return LanguageProvider(
        "local_ollama", model, transport=httpx.MockTransport(response)
    )
