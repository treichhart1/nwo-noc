"""Every private API route needs a session. New open routes must be added here on purpose."""
from fastapi.testclient import TestClient

from app.main import app

# Login and health; the other two check their own signature or scoped token.
OPEN = {("GET", "/health"), ("POST", "/api/auth/login"), ("POST", "/api/fiber-designer-ingest/v1/sources/{id}/exports"),
        ("GET", "/api/analytics-scrape/v1/metrics")}


def calls(dependant):
    found = {getattr(dependant.call, "__name__", "")} if dependant.call else set()
    for child in dependant.dependencies:
        found |= calls(child)
    return found


def routes(items, prefix=""):
    for route in items:
        if hasattr(route, "dependant"):
            yield route, prefix + route.path
        elif hasattr(route, "original_router"):
            yield from routes(route.original_router.routes, prefix + getattr(route, "prefix", ""))


def test_only_the_reviewed_routes_are_open():
    every = list(routes(app.routes))
    assert len(every) > 500
    unauthenticated = {(m, path) for route, path in every if "current_user" not in calls(route.dependant) for m in route.methods}
    assert unauthenticated == OPEN


def test_the_machine_endpoints_refuse_an_unauthenticated_caller():
    client = TestClient(app, base_url="https://testserver")
    assert client.post("/api/fiber-designer-ingest/v1/sources/1/exports", content=b"{}").status_code in {401, 403}
    assert client.get("/api/analytics-scrape/v1/metrics").status_code in {401, 403, 404}
