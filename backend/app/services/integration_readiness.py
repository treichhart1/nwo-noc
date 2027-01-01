"""Private readiness inventory; configuration metadata is administrator-only. No transport, secret decryption or writes.

Configuration presence and recorded activity are deliberately not live acceptance.
Per-device model/firmware approval remains an operator-controlled evidence process.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import select, func, or_
from app.core.config import settings
from app.models.entities import Integration, UISPServer
from app.notifications.models import NotificationCredential
from app.notifications.sms_models import SMSProviderConfig
from app.notifications.slack_models import SlackIntegration
from app.notifications.email_models import EmailProvider
from app.notifications.pushover_models import PushoverIntegration
from app.customers.powercode_models import PowercodeConnection
from app.integrations.radio_snmp import CAPABILITIES
from app.services.microwave_model import CarrierMetrics, LinkMetrics, ENUMS

CATALOG = Path(__file__).parents[1] / 'data' / 'integration-readiness.json'


def catalog():
    data = json.loads(CATALOG.read_text())
    for item in data['integrations']:
        profile = item.pop('capability_profile', None)
        if profile in CAPABILITIES:
            item['supported_metrics'] = sorted(CAPABILITIES[profile])
            item['metric_scope'] = 'Representable only with an approved firmware-specific mapping; not a hardware claim'
        elif profile == 'microwave':
            item['supported_metrics'] = sorted(['carrier.' + k for k in CarrierMetrics.model_fields]
                + ['link.' + k for k in LinkMetrics.model_fields]
                + ['carrier.' + k for k in {'modulation', 'adaptive_modulation', 'errors', 'radio_status'} | {k for k in ENUMS if k.startswith('alarm_')}]
                + ['link.ethernet_status', 'link.firmware_version', 'link.hardware_id'])
            item['metric_scope'] = 'Typed microwave representation; exact model/MIB/secure transport not certified'
        else:
            item['metric_scope'] = 'Documented software contract only; verify every optional field on the exact build'
        item['last_verified_connection'] = None
        item['live_acceptance'] = 'NOT TESTED'
        item.update(configuration_status='administrator_review_required', credentials_stored=None,
            recorded_activity_at=None, recorded_callback_at=None,
            activity_scope='No verified live connection evidence is supplied by this view.',
            activation_authorized_by_this_view=False)
    return data


def readiness(db):
    data = catalog()
    from app.models.entities import MonitoringWorker
    now = datetime.now(timezone.utc)
    phase = db.scalar(select(MonitoringWorker.phase).where(
        MonitoringWorker.phase.in_(("core_readonly_fixture", "core_readonly_pilot")),
        MonitoringWorker.heartbeat_at >= now-timedelta(seconds=60), MonitoringWorker.heartbeat_at <= now,
    ).order_by(MonitoringWorker.heartbeat_at.desc()).limit(1))
    data['operational_worker'] = {
        'state': phase or 'no_current_readonly_worker',
        'scope': 'Recorded worker heartbeat only. Web application settings stay offline; signed worker activation is separate. Fixture activity is not live acceptance.',
        'production_authorized': False,
    }
    # Explicit projections avoid loading credentials, sender addresses, tokens,
    # private endpoint URLs, message bodies or arbitrary provider configuration.
    credentials = set(db.scalars(select(NotificationCredential.provider).where(NotificationCredential.provider.in_(['sms.native.twilio','sms.native.telnyx','native_slack','email.native.sendgrid','email.native.smtp','powercode','native_pushover']))))
    activity = {r.name: r.last_success_at for r in db.execute(select(Integration.name, Integration.last_success_at).where(or_(Integration.name.in_(['mikrotik','uisp']),Integration.name.like('uisp:%'))))}
    uisp_source_count = int(db.scalar(select(func.count()).select_from(UISPServer).where(UISPServer.id != '')) or 0)
    sms = {r.name: r for r in db.execute(select(SMSProviderConfig.name, SMSProviderConfig.enabled,
        SMSProviderConfig.live_authorized, SMSProviderConfig.last_submission_at, SMSProviderConfig.last_callback_at).where(SMSProviderConfig.name.in_(['twilio','telnyx'])))}
    email = {r.name: r for r in db.execute(select(EmailProvider.name, EmailProvider.live_authorized,
        EmailProvider.last_submission_at, EmailProvider.last_callback_at).where(EmailProvider.name.in_(['sendgrid','smtp'])))}
    slack = db.execute(select(SlackIntegration.id, SlackIntegration.live_authorized,
        SlackIntegration.last_submission_at, SlackIntegration.last_callback_at).where(SlackIntegration.id == 1)).first()
    powercode = db.scalar(select(PowercodeConnection.id).where(PowercodeConnection.id == 1))
    pushover = db.scalar(select(PushoverIntegration.id).where(PushoverIntegration.id == 1))
    pushover_at = db.scalar(select(PushoverIntegration.last_submission_at).where(PushoverIntegration.id == 1))
    for item in data['integrations']:
        name = item['id']; declared = False; observed = None; callback = None
        if name == 'mikrotik-native':
            declared = bool(settings.mikrotik_native_config_file or settings.mikrotik_native_registry_file)
            observed = activity.get('mikrotik')
        elif name == 'mikrotik-rest':
            declared = bool(settings.mikrotik_base_url)
            observed = activity.get('mikrotik')
        elif name == 'uisp':
            declared = bool(settings.uisp_base_url or uisp_source_count)
            observations=[at for key,at in activity.items() if (key=='uisp' or key.startswith('uisp:')) and at is not None]
            observed = max(observations,default=None)
            item['configured_source_count'] = uisp_source_count + int(bool(settings.uisp_base_url))
        elif name == 'powercode':
            declared = bool(powercode)
        elif name in {'twilio', 'telnyx'}:
            row = sms.get(name); declared = row is not None
            if row: observed, callback = row.last_submission_at, row.last_callback_at
        elif name in {'sendgrid', 'smtp'}:
            row = email.get(name); declared = row is not None
            if row: observed, callback = row.last_submission_at, row.last_callback_at
        elif name == 'pushover':
            declared, observed = pushover is not None, pushover_at
        elif name in {'standard-snmp', 'ups-mib', 'icmp-reachability'}:
            declared = bool(settings.rf_scheduler_manifest_file) and (settings.reachability_icmp_enabled if name == 'icmp-reachability' else settings.snmp_standard_enabled)
        elif name == 'slack':
            declared = slack is not None
            if slack: observed, callback = slack.last_submission_at, slack.last_callback_at
        else:
            declared = bool(settings.rf_scheduler_manifest_file) if name in {'airmax','cambium','racom','aviat'} else False
        credential_key = {'twilio':'sms.native.twilio','telnyx':'sms.native.telnyx','slack':'native_slack',
                          'sendgrid':'email.native.sendgrid','smtp':'email.native.smtp','powercode':'powercode','pushover':'native_pushover'}.get(name)
        item.update(configuration_status='declared_unverified' if declared else 'not_configured',
            credentials_stored=(credential_key in credentials) if credential_key else None,
            recorded_activity_at=observed, recorded_callback_at=callback,
            activity_scope='Unclassified recorded activity; may be synthetic. Not verified live connectivity or delivery.',
            activation_authorized_by_this_view=False)
    return data
