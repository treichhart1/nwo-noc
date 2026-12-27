"""Build Slack evidence solely from existing records; never export free-form PII."""

from datetime import timedelta
import math
from sqlalchemy import select
from app.models.entities import (
    Incident,
    Device,
    NetworkLink,
    MonitoringAlert,
    MonitoringWorker,
    AuditLog,
)
from app.field.models import WorkOrder
from app.maintenance_ops.models import Schedule
from app.signup.models import Application, AppWork
from app.tower_health.models import TowerFinding
from app.notifications.models import NotificationPlan, NotificationMaintenance
from app.notifications.service import utc, clock, digest
from app.notifications.slack_contracts import EVENTS

RULES = {
    "temperature_high": "temperature",
    "temperature_critical": "temperature",
    "commercial_power_lost": "power_failure",
    "low_dc_voltage": "low_battery",
    "low_battery_voltage": "low_battery",
    "rf_degraded": "rf_degradation",
    "low_rssi": "rf_degradation",
    "management_unreachable": "tower_outage",
    "interface_down": "backhaul_outage",
    "ups_warning": "low_battery",
    "low_signal": "rf_degradation",
    "low_snr": "rf_degradation",
    "low_capacity": "congestion",
    "high_utilization": "congestion",
    "overheating": "temperature",
    "wireless_outage": "sector_outage",
    "ethernet_failure": "backhaul_outage",
    "rising_noise": "suspected_interference",
    "collector_failure": "collector_failure",
    "collection_failure": "collector_failure",
    "stale": "collector_failure",
    "power_loss": "power_failure",
    "ac_loss": "power_failure",
    "low_voltage": "low_battery",
    "battery_low": "low_battery",
    "ospf_adjacency": "ospf_failure",
    "ospf_down": "ospf_failure",
    "ospf_session_down": "ospf_failure",
    "ospf_flapping": "ospf_failure",
    "bgp_session_down": "bgp_failure",
    "bgp_flapping": "bgp_failure",
    "device_unreachable": "device_unreachable",
    "high_packet_loss": "connection_quality",
    "high_latency": "connection_quality",
    "interface_flapping": "interface_problem",
    "interface_errors": "interface_problem",
    "interface_discards": "interface_problem",
    "interface_utilization": "congestion",
    "supply_warning": "power_failure",
    "ups_on_battery": "power_failure",
    "battery_charge_low": "low_battery",
    "ups_runtime_low": "low_battery",
    "ups_overload": "power_failure",
    "cabinet_temperature_high": "temperature",
    "humidity_high": "environment_warning",
    "door_open": "site_access",
}
METRICS = {
    "rssi_dbm": (-150, 0),
    "signal": (-150, 0),
    "snr_db": (-20, 100),
    "snr": (-20, 100),
    "temperature_c": (-80, 150),
    "temperature": (-80, 150),
    "voltage": (0, 1000),
    "battery_voltage": (0, 1000),
    "utilization": (0, 100),
    "cpu_percent": (0, 100),
    "capacity_mbps": (0, 1000000),
}


def metrics(value):
    if not isinstance(value, dict):
        return {}
    return {
        k: v
        for k, v in value.items()
        if k in METRICS
        and not isinstance(v, bool)
        and isinstance(v, (float, int))
        and math.isfinite(v)
        and METRICS[k][0] <= v <= METRICS[k][1]
    }


def snapshot(db, kind, identifier, now=None):
    now = now or clock()
    base = {
        "source_kind": kind,
        "source_id": str(identifier),
        "severity": "warning",
        "event": "incident_update",
        "incident_id": None,
        "site_id": None,
        "device_id": None,
        "link_id": None,
        "sector_id": None,
        "work_order_id": None,
        "technician_id": None,
        "customer_impact_count": None,
        "duration_seconds": None,
        "metrics": {},
        "confidence": "Recorded source; physical cause not confirmed",
        "safe_steps": "Review current monitoring evidence in the private NOC; request qualified technician investigation. Do not change equipment automatically.",
    }
    row = None
    if kind == "support_ticket":
        from app.customer_support.models import Ticket
        from app.customer_support.channels import policy as support_policy
        from app.signup import crypto
        row = db.scalar(select(Ticket).where(Ticket.reference == str(identifier), Ticket.closed_at.is_(None), Ticket.status.notin_(['resolved','closed'])))
        if row and row.wrapped_key:
            data = crypto.unseal(row, row.pii_ciphertext)
            overdue = utc(row.created_at) < now - timedelta(hours=support_policy(db)[1].overdue_hours)
            base['event'] = 'support_high_priority' if row.priority == 'high' else 'support_overdue' if overdue else 'support_related_outage' if data.get('outage_association') else 'support_unresolved'
            base['technician_id'] = row.assigned_to
            version = [row.revision, base['event']]; started = row.created_at
        else: row = None
    elif kind == "support_conversation":
        from app.customer_support.models import Conversation
        row = db.get(Conversation, str(identifier))
        if row and row.state != 'closed' and ((row.verification_attempts >= 5 and not row.verified_at) or row.state in {'human_required','human_requested'}):
            base['event'] = 'support_verification_failed' if row.verification_attempts >= 5 and not row.verified_at else 'support_human_requested'
            version = [row.control_revision, row.state, row.verification_attempts]; started = row.created_at
        else: row = None
    elif kind == "support_delivery":
        from app.customer_support.channel_models import SupportEnvelope
        from app.notifications.models import NotificationDelivery
        row = db.get(NotificationDelivery, int(identifier))
        if row and db.get(SupportEnvelope, row.id) and row.state in {'failed','dead_letter','reconciliation_required'}:
            base['event'] = 'support_delivery_failed'; base['confidence']='Recorded submission state: '+row.state+'; provider acceptance or final delivery may remain unknown'; version = [row.id, row.state]; started = db.get(NotificationPlan,row.plan_id).created_at
        else: row = None
    elif kind == "support_abuse":
        from app.customer_support.channel_models import SupportInbound
        row = db.get(SupportInbound,str(identifier))
        if row and row.outcome == 'rate_limited':
            base['event'] = 'support_abuse'; base['confidence']='Recorded rate-limit restriction; malicious intent is not established'; version = [row.event_key,row.outcome]; started = row.processed_at
        else: row = None
    elif kind == "cancellation":
        from app.retention.models import Case, CaseService, Policy
        row = db.get(Case, int(identifier))
        if row and not row.redacted_at:
            p = db.get(Policy, row.policy_id)
            links = list(db.scalars(select(CaseService).where(CaseService.case_id == row.id)))
            sites = {r.snapshot.get('site_id') for r in links if r.snapshot.get('site_id')}
            overdue = any(r.equipment_return_required and r.equipment_due and r.equipment_due < now.date() and not r.equipment_returned_at for r in links)
            unresolved = row.status not in {'withdrawn','closed','disconnected'} and utc(row.created_at) < now - timedelta(days=p.unresolved_days)
            base.update(cancellation_id=row.id,event='equipment_return_overdue' if overdue else 'cancellation_unresolved' if unresolved else 'retention_review' if row.retention_state != 'pending_review' else 'cancellation_request', site_id=next(iter(sites)) if len(sites)==1 else None, confidence='Operator-reviewed cancellation workflow; no customer information included')
            if len(sites)==1:
                from app.retention.analytics import summary
                report=summary(db, now.strftime('%Y-%m'), next(iter(sites)))
                if report['observed_unique_service_cancellations'] >= p.tower_churn_threshold:
                    base['event']='tower_churn'
            version=[row.revision, row.status, row.retention_state, base['event'], [(r.id,str(r.equipment_due),str(r.equipment_returned_at)) for r in links]]
            started=row.created_at
        else:
            row=None
    elif kind == "incident":
        row = db.get(Incident, int(identifier))
        if row:
            d = db.get(Device, row.device_id) if row.device_id else None
            l = db.get(NetworkLink, row.link_id) if row.link_id else None
            event = (
                "core_outage"
                if d and d.role in {"core", "core_router"}
                else "fiber_outage"
                if l and l.link_type == "fiber"
                else "backhaul_outage"
                if l
                else "sector_outage"
                if row.sector_id
                else "tower_outage"
            )
            if row.status == "closed":
                event = "incident_closed"
            elif row.status == "resolved" and row.resolved_at:
                event = "incident_update"  # restoration requires the canonical verified recovery plan
            base.update(
                event=event,
                severity=row.severity,
                incident_id=row.id,
                site_id=row.site_id,
                device_id=row.device_id,
                sector_id=row.sector_id,
                link_id=row.link_id,
                technician_id=row.assigned_to_user_id,
                customer_impact_count=row.customer_impact
                if isinstance(row.customer_impact, int) and row.customer_impact >= 0
                else None,
            )
            version = [
                row.revision,
                row.status,
                row.assigned_to_user_id,
                row.acknowledged_at.isoformat() if row.acknowledged_at else None,
            ]
            started = row.started_at
            observed = row.resolved_at or row.acknowledged_at
            if observed:
                base["duration_seconds"] = max(
                    0, int((utc(observed) - utc(started)).total_seconds())
                )
    elif kind in {"monitoring", "tower"}:
        row = db.get(
            MonitoringAlert if kind == "monitoring" else TowerFinding, int(identifier)
        )
        if row:
            event = RULES.get(row.rule)
            if kind == "monitoring" and row.category == "interface" and row.rule == "interface_down":
                event = "interface_problem"  # One port; its role is not recorded.
            if not event:
                raise ValueError("No verified Slack mapping for this telemetry rule")
            cleared = row.state == "cleared" and row.cleared_at is not None
            if cleared:
                event = "recovery"
            d = db.get(Device, row.device_id)
            if not cleared:
                # Planned work: history and the alert remain, delivery does not.
                from app.services.maintenance_scope import current
                if current(db, now=now).device(
                    row.device_id, d.wisp_site_id if d else None, rule=row.rule,
                    series=getattr(row, "series", None), category=getattr(row, "category", None),
                ):
                    raise ValueError("Covered by active maintenance")
            base.update(
                event=event,
                severity=(
                    row.severity
                    if kind == "monitoring"
                    else "critical"
                    if row.priority in {"critical", "urgent"}
                    else "warning"
                ),
                incident_id=row.incident_id,
                device_id=row.device_id,
                site_id=(d.wisp_site_id if d else None)
                if kind == "monitoring"
                else row.site_id,
                metrics=metrics(row.evidence),
            )
            # One revision per episode and state. Re-observing the same condition
            # must not void a review or produce another draft.
            version = [
                row.state,
                row.episode if kind == "monitoring" else utc(row.first_seen).isoformat(),
                row.rule,
                base["severity"],
            ]
            started = row.first_seen_at if kind == "monitoring" else row.first_seen
    elif kind == "work_order":
        row = db.get(WorkOrder, int(identifier))
        if row:
            install = db.scalar(
                select(AppWork).where(AppWork.work_order_id == row.id)
            )
            base.update(
                event="installation" if install and install.kind == "installation" else "technician_assignment",
                work_order_id=row.id,
                site_id=row.site_id,
                incident_id=row.incident_id,
                technician_id=row.technician_id,
                severity="critical"
                if row.priority in {"critical", "urgent"}
                else "info",
            )
            version = [
                row.revision,
                row.status,
                row.technician_id,
                row.scheduled_at.isoformat() if row.scheduled_at else None,
            ]
            started = row.created_at
    elif kind == "maintenance":
        row = db.get(Schedule, int(identifier))
        if row:
            base.update(
                event="overdue_maintenance"
                if row.active and utc(row.next_due_at) < now
                else "maintenance",
                site_id=row.site_id,
                technician_id=row.technician_id,
                severity="warning" if utc(row.next_due_at) < now else "info",
            )
            version = [
                row.revision,
                row.active,
                utc(row.next_due_at).isoformat(),
                base["event"],
            ]
            started = row.next_due_at
    elif kind == "notification_maintenance":
        row = db.get(NotificationMaintenance, int(identifier))
        if row:
            base.update(
                event="maintenance", severity="info", site_id=row.target.get("site_id")
            )
            version = [
                row.id,
                row.revision,
                row.status,
                row.starts_at.isoformat(),
                row.ends_at.isoformat(),
                row.target,
            ]
            started = row.starts_at
    elif kind == "signup":
        row = db.get(Application, int(identifier))
        if row:
            base.update(
                event={"under_review":"application_review","qualification_pending":"application_review","quote_pending":"quote_approval","installation_scheduled":"installation_scheduled","installed":"installation_completed","completed":"installation_completed"}.get(row.state,"signup"),
                site_id=row.proposed_site_id,
                technician_id=None,
                severity="info",
            )
            work=db.scalar(select(AppWork).where(AppWork.application_id==row.id).order_by(AppWork.id.desc()).limit(1))
            appointment=db.get(WorkOrder,work.work_order_id) if work else None
            if appointment:
                base.update(technician_id=appointment.technician_id,work_order_id=appointment.id)
                if work.kind=='survey' and row.state=='survey_scheduled':base['event']='technician_assignment'
            if appointment and work.kind=='installation' and appointment.scheduled_at and utc(appointment.scheduled_at)<now and appointment.status not in {'completed','cancelled'}:
                base['event']='installation_overdue'
            version = [row.revision, row.state, row.assigned_to, appointment.revision if appointment else None,base['event']]
            started = row.created_at
    elif kind == "worker":
        row = db.get(MonitoringWorker, str(identifier))
        if row:
            base.update(
                event="application_health",
                severity="critical"
                if utc(row.heartbeat_at) < now - timedelta(minutes=5)
                else "info",
            )
            version = [utc(row.heartbeat_at).isoformat(), row.phase, base["severity"]]
            started = row.heartbeat_at
    elif kind == "audit":
        row = db.get(AuditLog, int(identifier))
        if row:
            allowed = {
                "bdc.deadline_reminder_prepared": "compliance_deadline",
                "backup_failed": "backup_failure",
                "recovery_failed": "recovery_failure",
                "host.backup_failed": "backup_failure",
                "host.recovery_failed": "recovery_failure",
            }
            if row.action not in allowed:
                raise ValueError("No supported verified operational audit event")
            base.update(event=allowed[row.action], severity="warning" if row.action=="bdc.deadline_reminder_prepared" else "critical")
            version = [row.id, row.action]
            started = row.created_at
    elif kind == "plan":
        row = db.get(NotificationPlan, int(identifier))
        if row:
            if not row.incident_id and not row.maintenance_id:
                raise ValueError("Unsupported legacy plan source")
            if row.incident_id:
                base = snapshot(db, "incident", str(row.incident_id), now)
            else:
                m = db.get(NotificationMaintenance, row.maintenance_id)
                if not m:
                    raise LookupError()
                base.update(
                    event="maintenance",
                    site_id=m.target.get("site_id"),
                    severity="info",
                )
            event = (row.snapshot.get("request", {}).get("evidence") or {}).get(
                "event_type"
            )
            mapping = {
                "tower_power": "power_failure",
                "ups_warning": "low_battery",
                "severe_degradation": "rf_degradation",
                "high_utilization": "congestion",
                "monitoring_failure": "collector_failure",
                "backhaul_outage": "backhaul_outage",
                "fiber_outage": "fiber_outage",
                "sector_outage": "sector_outage",
            }
            if row.kind == "restoration":
                evidence = row.snapshot.get("request", {}).get("evidence", {})
                if (
                    not evidence.get("recovery_verified")
                    or evidence.get("recovery_samples", 0) < 3
                ):
                    raise ValueError("Verified recovery evidence required")
                base["event"] = "recovery"
            elif event in mapping:
                base["event"] = mapping[event]
            base.update(
                source_kind="plan", source_id=str(row.id), severity=row.severity
            )
            version = [row.fingerprint, row.status, base.get("source_revision")]
            started = row.created_at
    else:
        raise ValueError("Unsupported event source")
    if row is None:
        raise LookupError()
    if base["event"] not in EVENTS or base["severity"] not in {
        "info",
        "warning",
        "critical",
    }:
        raise ValueError("Source event/severity unavailable")
    base["detected_at"] = utc(started).isoformat()
    base["source_revision"] = digest(version)
    # Never copy titles/names, descriptions, notes, customer contact, addresses,
    # raw root cause strings, arbitrary evidence or host file paths to Slack.
    return base


def payload(fields, config, *, delivery_id, thread_ts=None):
    names = {
        "incident_id": "Incident",
        "cancellation_id": "Cancellation request",
        "site_id": "Site",
        "device_id": "Device",
        "link_id": "Link",
        "sector_id": "Sector",
        "work_order_id": "Work order",
        "technician_id": "Assigned NOC user",
    }
    lines = ["AI NOC " + fields["event"].replace("_", " ") + " — " + fields["severity"]]
    lines += [
        label + " #" + str(fields[k])
        for k, label in names.items()
        if fields.get(k) is not None
    ]
    lines += ["Detected " + fields["detected_at"], fields["confidence"]]
    lines.append(
        "Duration at recorded observation: "
        + (
            str(fields["duration_seconds"]) + " seconds"
            if fields.get("duration_seconds") is not None
            else "unavailable"
        )
    )
    if fields.get("customer_impact_count") is not None:
        lines.append(
            "Potential customer impact (recorded/estimated): "
            + str(fields["customer_impact_count"])
        )
    lines.append(
        "Telemetry: "
        + (
            ", ".join(k + "=" + str(v) for k, v in fields["metrics"].items())
            or "unavailable"
        )
    )
    lines.append(fields["safe_steps"])
    # Stable content is bound to the source revision and delivery ID; do not put
    # mutable wall-clock duration in a retry/reconciliation fingerprint.
    lines.append("NOC notification #" + str(delivery_id))
    text = "\n".join(lines)
    blocks = [
        {
            "type": "section",
            "text": {"type": "plain_text", "text": text, "emoji": False},
        }
    ]
    if fields.get("incident_id"):
        url = config["dashboard_origin"] + "/?incident=" + str(fields["incident_id"])
        buttons = [
            {
                "type": "button",
                "text": {"type": "plain_text", "text": "Open private NOC"},
                "url": url,
                "action_id": "noc_open",
                "value": str(delivery_id),
            }
        ]
        if config["mode"] == "bot" and config.get("interactions_enabled"):
            buttons += [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": label},
                    "action_id": action,
                    "value": str(delivery_id),
                }
                for action, label in [
                    ("noc_ack", "Acknowledge"),
                    ("noc_review", "Request technician review"),
                ]
            ]
        # URL buttons also produce interactions; webhook mode has no receiver.
        if config["mode"] == "bot" and config.get("interactions_enabled"):
            blocks.append({"type": "actions", "elements": buttons})
        else:
            text += "\nPrivate NOC: " + url
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "plain_text", "text": "Private NOC: " + url},
                }
            )
    else:
        # Work orders, schedules and application-health sources need an
        # authenticated destination too; do not invent unsupported deep links.
        url = config["dashboard_origin"] + "/"
        text += "\nPrivate NOC: " + url
        blocks.append(
            {
                "type": "section",
                "text": {"type": "plain_text", "text": "Private NOC: " + url},
            }
        )
    result = {
        "text": text,
        "blocks": blocks,
        "unfurl_links": False,
        "unfurl_media": False,
    }
    if thread_ts:
        result["thread_ts"] = thread_ts
    return result
