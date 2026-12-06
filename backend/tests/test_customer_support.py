from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import get_db
from app.customer_support import public
from app.signup.public_app import app


def test_public_support_submits_only_encrypted_ticket_and_returns_reference(monkeypatch):
    class Database:
        params = None

        def execute(self, _statement):
            pass

        def scalar(self, statement, params):
            assert "public.noc_support_submit" in str(statement)
            self.params = params
            return params["ref"]

        def commit(self):
            pass

    db = Database()
    monkeypatch.setattr(settings, "customer_support_enabled", True)
    monkeypatch.setattr(settings, "signup_public_enabled", True)
    monkeypatch.setattr(public.shared, "csrf_check", lambda *args: None)
    budget_calls = []
    monkeypatch.setattr(public.shared, "budget", lambda *args, **kwargs: budget_calls.append((args[-1], kwargs)))
    monkeypatch.setattr(public.providers, "turnstile", lambda *args: True)
    monkeypatch.setattr(public.crypto, "digest", lambda *args: "digest")

    def encrypt(record, payload):
        assert payload["troubleshooting"] == "attempted"
        assert payload["phone"] == "4195550100"
        record.wrapped_key = "wrapped"
        record.pii_ciphertext = "sealed"

    monkeypatch.setattr(public.crypto, "initialize", encrypt)
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    with TestClient(app) as client:
        response = client.post("/public/support/tickets", json={
            "submission_key": str(uuid4()),
            "phone": "419-555-0100",
            "address": "100 Example Road",
            "issue": "No internet",
            "troubleshooting": "attempted",
            "turnstile_token": "test-token",
        })
        assert response.status_code == 200
        assert budget_calls == [
            ("support_submit", {}),
            ("support_submit", {"contact_key": "4195550100"}),
        ]
        assert response.json() == {"reference": db.params["ref"]}
        assert db.params["wrapped"] == "wrapped" and db.params["pii"] == "sealed"
        assert "419-555-0100" not in str(db.params)
        assert client.get("/api/customer-support/tickets").status_code == 404
        assert client.get("/public/support/tickets").status_code == 405
