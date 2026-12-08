"""Operator-configured local office hours, not a promised response SLA."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .channels import policy
from . import engine


def availability(cfg, at):
    local = at.astimezone(ZoneInfo(cfg.timezone))

    def hours(day):
        return (
            None
            if day.date() in cfg.holidays
            else cfg.weekly_hours.get(str(day.weekday()))
        )

    current = hours(local)
    opened = bool(current and current.start <= local.hour < current.end)
    next_open = None
    for n in range(15):
        day = local + timedelta(days=n)
        h = hours(day)
        if h:
            candidate = day.replace(hour=h.start, minute=0, second=0, microsecond=0)
            if candidate > local:
                next_open = candidate.isoformat()
                break
    return {
        "configured": cfg.schedule_enabled,
        "human_office_hours": opened if cfg.schedule_enabled else None,
        "timezone": cfg.timezone,
        "next_office_opening": next_open if cfg.schedule_enabled else None,
        "response_time_promised": False,
    }


def apply_availability(db, c, answer, at):
    cfg = policy(db)[1]
    if not cfg.schedule_enabled:
        return answer
    state = availability(cfg, at)
    if state["human_office_hours"]:
        return answer
    data = engine.operator_data(c)
    data["follow_up"] = {
        "status": "prepared_not_sent",
        "office_opening": state["next_office_opening"],
        "reason": "outside_configured_office_hours",
        "at": at.isoformat(),
        "confirmed_incident_review": bool(
            cfg.after_hours_incident_review
            and c.public_snapshot.get("known_outage") is True
        ),
    }
    engine.save_operator(c, data)
    if data["follow_up"]["confirmed_incident_review"]:
        c.state = "human_requested"
    # Preserve authoritative outage, confirmed ticket, human-control and feedback messages.
    if answer["step"] in {
        "known_outage",
        "ticket_confirmed",
        "ticket_feedback",
        "human",
        "billing",
    }:
        return {**answer, "text": answer["text"] + " " + cfg.after_hours_message}
    if cfg.after_hours == "human_review":
        c.state = "human_requested"
        return {
            "text": cfg.after_hours_message,
            "step": "human",
            "ai_status": "disabled",
        }
    return {**answer, "text": answer["text"] + " " + cfg.after_hours_message}


def ai_window_allowed(db, at, *, sms=False):
    cfg = policy(db)[1]
    if not cfg.schedule_enabled:
        if not sms or cfg.after_hours == "approved_guidance":
            return True
        local = at.astimezone(ZoneInfo(cfg.timezone))
        return (
            local.weekday() < 5
            and cfg.business_start_hour <= local.hour < cfg.business_end_hour
        )
    return (
        not cfg.schedule_enabled
        or availability(cfg, at)["human_office_hours"]
        or cfg.after_hours == "approved_guidance"
    )
