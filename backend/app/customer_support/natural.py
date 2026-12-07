"""Evidence-constrained language selection. Models never see raw customer messages.

The deterministic decision chooses the evidence class. A model may select an
operator-approved response revision within that class; arbitrary model prose,
tools, URLs, unapproved claims and cross-class responses are rejected.
"""

import json
import re
import httpx
from sqlalchemy import select, func, text
from app.core.config import settings
from app.signup import crypto
from app.signup.models import PublicBudget
from app.notifications.models import NotificationCredential
from app.notifications.secrets import unseal
from .channel_models import SupportKnowledge
from .channels import policy
from .models import now


def approved_text(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 640:
        raise ValueError("Bounded approved customer-facing text required")
    if re.search(
        r"(?:\b\d{1,3}\.){3}\d{1,3}\b|https?://|[\w.+-]+@[\w.-]+|\b(?:password|private key|api key|sudo|ssh|telnet|reboot|factory reset|restor(?:ed|ation) (?:at|by|in))\b",
        value,
        re.I,
    ):
        raise ValueError(
            "Private identifiers, external resources, commands and restoration promises are prohibited"
        )
    if re.search(
        r"(?:[A-Fa-f0-9]{1,4}:){2}|\b\+?\d[\d ()-]{8,}\d\b|\b(?:tower|backhaul|operational|restoration|megabits|Mbps|dBm)\b",
        value,
        re.I,
    ):
        raise ValueError(
            "Private infrastructure, contact details and unsupported operational claims are prohibited"
        )
    if any(ord(x) < 32 and x not in "\n\t" for x in value):
        raise ValueError("Unsafe text")
    return value


class LanguageProvider:
    def __init__(self, name, model, *, secret=None, transport=None):
        if transport is not None and not isinstance(transport, httpx.MockTransport):
            raise ValueError("MockTransport only")
        self.name, self.model, self.secret, self.transport = (
            name,
            model,
            secret,
            transport,
        )

    def choose(self, choices):
        if self.transport is None:
            if settings.offline_mode or not settings.customer_support_ai_enabled:
                raise ValueError("AI host authorization required")
            if (
                self.name == "openai"
                and not settings.customer_support_cloud_ai_approved
            ):
                raise ValueError("Cloud AI egress not approved")
        prompt = json.dumps(
            {
                "instruction": "Select one approved response ID. Return only JSON with id. No tools.",
                "choices": choices,
            },
            sort_keys=True,
        )
        # Only approved finite public text, never account/contact IDs, raw prompts, topology or diagnostic JSON.
        if self.name == "local_ollama":
            url = "http://ollama:11434/api/chat"
            headers = {}
            body = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": "json",
                "options": {"num_predict": 32, "num_ctx": 2048},
                "keep_alive": 0,
            }
        elif self.name == "openai":
            if not self.secret:
                raise ValueError("Cloud API credential unavailable")
            url = "https://api.openai.com/v1/responses"
            headers = {"Authorization": "Bearer " + self.secret}
            body = {
                "model": self.model,
                "input": prompt,
                "store": False,
                "max_output_tokens": 64,
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": "approved_response",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {"id": {"type": "integer"}},
                            "required": ["id"],
                            "additionalProperties": False,
                        },
                    }
                },
            }
        else:
            raise ValueError("Unsupported AI provider")
        with httpx.Client(
            transport=self.transport,
            verify=True,
            follow_redirects=False,
            trust_env=False,
            timeout=httpx.Timeout(3, connect=1),
        ) as client:
            with client.stream("POST", url, json=body, headers=headers) as response:
                if response.status_code != 200:
                    raise ValueError("AI unavailable")
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 8192:
                        raise ValueError("AI response too large")
        value = json.loads(data)
        if self.name == "local_ollama":
            if value.get("message", {}).get("tool_calls"):
                raise ValueError("Tools prohibited")
            result = json.loads(value["message"]["content"])
        else:
            output = value.get("output", [])
            if len(output) != 1 or output[0].get("type") != "message":
                raise ValueError("Only a message response is supported")
            content = output[0].get("content", [])
            if len(content) != 1 or content[0].get("type") != "output_text":
                raise ValueError("Invalid AI response")
            result = json.loads(content[0]["text"])
        if (
            not isinstance(result, dict)
            or set(result) != {"id"}
            or type(result["id"]) is not int
        ):
            raise ValueError("Invalid AI response")
        if result["id"] not in {x["id"] for x in choices}:
            raise ValueError("Unapproved response")
        return result["id"]


def rewrite(db, answer, *, provider=None):
    try:
        row, cfg = policy(db, authorized=True)
    except ValueError:
        return answer
    # Never paraphrase outage/restoration/maintenance/staleness evidence. Rules remain authoritative.
    if (
        not cfg.ai_enabled
        or cfg.ai_provider == "disabled"
        or answer.get("step")
        not in {"scope", "wired", "lights", "human", "billing", "resolved"}
    ):
        return answer
    if answer.get("text", "").startswith(
        ("Network evidence", "A recorded maintenance")
    ):
        return answer
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(74006,1)")):
        return {**answer, "ai_status": "busy_fallback"}
    choices = list(
        db.scalars(
            select(SupportKnowledge)
            .where(SupportKnowledge.topic == answer["step"])
            .order_by(SupportKnowledge.id.desc())
            .limit(5)
        )
    )
    if not choices:
        return answer
    day = now().replace(hour=0, minute=0, second=0, microsecond=0)
    key = crypto.digest("support_language_day", day.isoformat())
    from sqlalchemy.dialects.postgresql import insert

    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    engine = create_engine(
        db.get_bind().engine.url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 2,
            "options": "-c statement_timeout=1000 -c lock_timeout=200",
        },
    )
    try:
        with engine.begin() as budget:
            count = budget.scalar(
                insert(PublicBudget)
                .values(key=key, window=day, count=1)
                .on_conflict_do_update(
                    index_elements=[PublicBudget.key, PublicBudget.window],
                    set_={
                        "count": func.least(
                            PublicBudget.count + 1, cfg.ai_daily_calls + 1
                        )
                    },
                )
                .returning(PublicBudget.count)
            )
    finally:
        engine.dispose()

    if (
        count > cfg.ai_daily_calls
        or cfg.ai_cost_per_call_microunits is None
        or count * cfg.ai_cost_per_call_microunits > cfg.ai_daily_budget_microunits
    ):
        return {**answer, "ai_status": "budget_blocked"}
    try:
        secret = None
        if cfg.ai_provider == "openai":
            credential = db.get(NotificationCredential, "support.ai.openai")
            if not credential:
                raise ValueError("AI credential unavailable")
            secret = unseal(
                settings.notifications_vault_key_file, credential.ciphertext
            )
        model = provider or LanguageProvider(
            cfg.ai_provider, cfg.ai_model, secret=secret
        )
        selected = model.choose(
            [{"id": x.id, "text": approved_text(x.text)} for x in choices]
        )
        value = next(x for x in choices if x.id == selected)
        return {
            **answer,
            "text": approved_text(value.text),
            "document": "approved-revision:" + str(value.id),
            "ai_status": "approved_language_selection",
        }
    except (ValueError, KeyError, TypeError, StopIteration, httpx.HTTPError, OSError):
        return {**answer, "ai_status": "failed_safe_fallback"}
