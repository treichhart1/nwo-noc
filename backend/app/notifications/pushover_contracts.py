from typing import Literal
from urllib.parse import urlsplit
from pydantic import Field, SecretStr, model_validator
from app.customers.contracts import SafeModel
from app.notifications.slack_contracts import EVENTS

ALIAS = r"^[a-z0-9][a-z0-9_-]{0,39}$"


class Recipient(SafeModel):
    """A reviewed staff member (user_id) or a Pushover delivery group (none)."""
    user_id: int | None = Field(None, ge=1)


class PushoverConfig(SafeModel):
    enabled: bool = False
    recipients: dict[str, Recipient] = Field(min_length=1, max_length=30)
    routes: dict[Literal["info", "warning", "critical"], str]
    event_routes: dict[str, str] = Field(default_factory=dict, max_length=40)
    dashboard_origin: str = Field(max_length=255)
    registration_reference: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9_.:/ -]+$")
    minimum_severity: Literal["info", "warning", "critical"] = "warning"
    # Emergency repeats until acknowledged; only critical events may use it.
    critical_priority: Literal[1, 2] = 2
    retry_seconds: int = Field(60, ge=30, le=10800)
    expire_seconds: int = Field(1800, ge=30, le=10800)
    cooldown_seconds: int = Field(300, ge=60, le=86400)
    max_per_hour: int = Field(100, ge=1, le=1000)
    on_call_enabled: bool = False

    @model_validator(mode="after")
    def valid(self):
        import re
        u = urlsplit(self.dashboard_origin)
        if (u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment
                or u.path not in {"", "/"}):
            raise ValueError("Private HTTPS dashboard origin required")
        self.dashboard_origin = self.dashboard_origin.rstrip("/")
        users = [r.user_id for r in self.recipients.values() if r.user_id]
        if (any(not re.fullmatch(ALIAS, a) for a in self.recipients) or len(users) != len(set(users))
                or set(self.routes) != {"info", "warning", "critical"}
                or not set(self.event_routes) <= EVENTS
                or not (set(self.routes.values()) | set(self.event_routes.values())) <= set(self.recipients)):
            raise ValueError("Every route requires one approved, unique recipient")
        if self.expire_seconds < self.retry_seconds or self.expire_seconds / self.retry_seconds > 50:
            raise ValueError("Pushover allows at most 50 emergency repeats")
        return self


class PushoverCredentials(SafeModel):
    application_token: SecretStr = Field(max_length=30)
    recipient_keys: dict[str, SecretStr] = Field(min_length=1, max_length=30)


class PushoverCancel(SafeModel):
    confirm: bool
    reference: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9_.:/ -]+$")
