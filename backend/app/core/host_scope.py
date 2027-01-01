"""Sources named by an active signed host authorization.

The web application stays offline. This only lets an administrator save and
approve a source that the separate collector worker is already authorized to
read. It opens no connection and enables no transport in this process.
"""
import json
from app.core.config import settings


def signed_source(provider, endpoint=None, address=None):
    if not settings.host_scope_origins:
        return False
    try:
        named = json.loads(settings.host_scope_origins)[provider]
        if endpoint is None:
            return bool(named)
        from app.integrations.read_only import origin, IntegrationFailure
        try:
            exact = origin(endpoint)
        except IntegrationFailure:
            return False
        return any(o == exact and address in (None, a) for o, a in named)
    except (ValueError, KeyError, TypeError):
        return False
