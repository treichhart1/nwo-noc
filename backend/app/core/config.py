from typing import Literal
from app.core.probe_config import DEFAULT_REDIS_URL, DEFAULT_PLANNING_STORAGE_ROOT
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    host_scope_origins: str = Field('',max_length=8192,repr=False)
    libreqos_enabled: bool = False
    libreqos_allowed_origins: str = ''
    libreqos_retention_batches: int = Field(3,ge=1,le=10)
    customer_status_rate_key_file: str = Field("", repr=False)
    grafana_allowed_origins: str = ''
    grafana_live_health_enabled: bool = False
    grafana_embed_approved: bool = False
    grafana_service_token_file: str = Field(default='',repr=False,exclude=True)
    analytics_metrics_token_file: str = Field(default='',repr=False,exclude=True)
    analytics_rollup_enabled: bool = False
    app_name: str = "NWO NOC"
    app_env: str = "production"
    api_docs_enabled: bool = False
    offline_mode: bool = False
    synthetic_monitoring_enabled: bool = False
    powercode_fixture_enabled: bool = False
    powercode_live_enabled: bool = False
    powercode_native_enabled: bool = False
    powercode_allowed_origins: str = ''
    powercode_allowed_addresses: str = ''
    customer_pii_encryption_enabled: bool = False
    ipam_discovery_enabled: bool = False
    signup_pii_key_file: str = Field(default='',repr=False,exclude=True)
    signup_public_origin: str = ''
    retention_public_enabled: bool = False
    customer_support_enabled: bool = False
    customer_support_worker_enabled: bool = False
    customer_support_ai_enabled: bool = False
    customer_support_cloud_ai_approved: bool = False
    customer_support_delivery_fixture: bool = False
    customer_support_ai_provider: Literal['disabled', 'local_ollama'] = 'disabled'
    customer_support_ai_model: str = 'operator-provisioned-model'
    customer_support_ai_daily_calls: int = Field(default=100, ge=0, le=1000)
    customer_support_source_max_age_seconds: int = Field(default=86400, ge=300, le=86400)
    customer_support_request_limit: int = Field(default=20, ge=1, le=60)

    signup_public_enabled: bool = False
    signup_public_test_mode: bool = False
    signup_turnstile_mode: Literal['disabled','turnstile','fixture'] = 'disabled'
    signup_turnstile_site_key: str = ''
    signup_turnstile_secret_file: str = Field(default='',repr=False,exclude=True)
    signup_geocoder: Literal['disabled','nominatim','fixture'] = 'disabled'
    signup_geocoder_origin: str = ''
    signup_geocoder_approved_origins: str = ''
    signup_geocoder_admin_approved: bool = False
    signup_trusted_proxy_cidrs: str = ''
    signup_retention_days: int = Field(365,ge=30,le=3650)
    @model_validator(mode='after')
    def signup_safety(self):
        test=self.offline_mode and self.app_env=='staging' and self.synthetic_monitoring_enabled
        if (self.signup_public_test_mode or self.signup_turnstile_mode=='fixture' or self.signup_geocoder=='fixture') and not test:
            raise ValueError('Signup fixtures require explicitly isolated synthetic staging')
        if self.signup_public_enabled:
            from urllib.parse import urlsplit
            p=urlsplit(self.signup_public_origin)
            if not p.hostname or p.username or p.password or p.path or p.query or p.fragment or (p.scheme!='https' and not(self.signup_public_test_mode and p.scheme=='http' and p.hostname=='127.0.0.1')):
                raise ValueError('Approved signup HTTPS origin required')
        return self

    maintenance_scheduler_enabled: bool = False
    maintenance_warranty_warning_days: int = Field(60,ge=0,le=3650)
    maintenance_repeat_service_count: int = Field(3,ge=2,le=100)
    maintenance_service_history_days: int = Field(90,ge=1,le=3650)
    maintenance_document_root: str = '/var/lib/nwo-noc/documents'
    maintenance_document_max_bytes: int = Field(5242880,ge=1024,le=10485760)
    maintenance_document_scanner: Literal['disabled','clamav','synthetic'] = 'disabled'
    maintenance_clamav_socket: str = '/run/clamav/clamd.sock'
    @model_validator(mode='after')
    def maintenance_safety(self):
        if self.maintenance_document_scanner=='synthetic' and not(self.offline_mode and self.app_env=='staging' and self.synthetic_monitoring_enabled):
            raise ValueError('Synthetic document scanner requires explicit offline synthetic staging')
        return self

    fiber_designer_heartbeat_file: str = "/var/lib/nwo-noc/documents/fiber-sync.heartbeat"
    fiber_designer_worker_enabled: bool = False
    fiber_designer_ingest_enabled: bool = False
    fiber_designer_key_file: str = Field(default="",repr=False,exclude=True)

    planning_worker_enabled: bool = False
    planning_storage_root: str = DEFAULT_PLANNING_STORAGE_ROOT
    planning_max_upload_bytes: int = Field(67108864,ge=1024,le=134217728)

    field_public_base_url: str = ""
    tower_health_enabled: bool = False
    tower_health_interval_seconds: int = Field(15,ge=15,le=300)
    tower_health_policy: dict = Field(default_factory=dict)
    down_detector_enabled: bool = False
    down_detector_interval_seconds: int = Field(30,ge=15,le=300)
    down_detector_policy: dict = Field(default_factory=dict)
    # Native SMS is a separate, explicit opt-in. Legacy mock-only gates remain.
    slack_callback_key_file: str = Field(default="", repr=False, exclude=True)
    slack_native_transport_enabled: bool = False
    slack_native_worker_enabled: bool = False
    slack_interaction_gateway_enabled: bool = False
    slack_egress_approved: bool = False
    slack_worker_interval_seconds: int = Field(5, ge=5, le=300)
    pushover_native_transport_enabled: bool = False
    pushover_native_worker_enabled: bool = False
    pushover_egress_approved: bool = False
    pushover_worker_interval_seconds: int = Field(10, ge=5, le=300)
    sms_callback_key_file: str = Field(default="", repr=False, exclude=True)
    email_callback_key_file: str = Field(default="",repr=False,exclude=True)
    email_native_transport_enabled: bool = False
    email_native_worker_enabled: bool = False
    email_worker_interval_seconds: int = Field(5, ge=5, le=300)
    email_egress_approved: bool = False
    email_callback_gateway_enabled: bool = False
    email_smtp_allowed_hosts: list[str] = []
    sms_native_transport_enabled: bool = False
    sms_native_worker_enabled: bool = False
    sms_worker_interval_seconds: int = Field(5, ge=5, le=300)
    sms_callback_gateway_enabled: bool = False
    sms_egress_approved: bool = False
    notifications_worker_enabled: bool = False
    notifications_auto_drafts_enabled: bool = False
    notifications_live_delivery_enabled: bool = False
    notifications_vault_key_file: str = Field(default='',repr=False,exclude=True)

    @model_validator(mode='after')
    def notification_isolation(self):
        if self.email_native_transport_enabled and (self.offline_mode or not self.email_egress_approved):
            raise ValueError("Native email requires explicit online egress approval")
        if self.email_native_worker_enabled and (not self.email_native_transport_enabled or self.notifications_worker_enabled):
            raise ValueError("Native email worker requires native transport and excludes legacy mock worker")
        if self.slack_native_transport_enabled and (self.offline_mode or not self.slack_egress_approved):
            raise ValueError("Native Slack requires explicit online egress approval")
        if self.slack_native_worker_enabled and (not self.slack_native_transport_enabled or self.notifications_worker_enabled):
            raise ValueError("Native Slack worker requires authorized exclusive native queue ownership")
        if self.pushover_native_transport_enabled and (self.offline_mode or not self.pushover_egress_approved):
            raise ValueError("Native Pushover requires explicit online egress approval")
        if self.pushover_native_worker_enabled and (not self.pushover_native_transport_enabled or self.notifications_worker_enabled):
            raise ValueError("Native Pushover worker requires authorized exclusive native queue ownership")
        if self.sms_native_worker_enabled and (not self.sms_native_transport_enabled or not self.sms_egress_approved or self.offline_mode or self.notifications_worker_enabled):
            raise ValueError('Native SMS worker requires explicit host/egress approval, online mode and exclusive queue ownership')
        if self.sms_native_transport_enabled and (self.offline_mode or not self.sms_egress_approved):
            raise ValueError('Native SMS transport requires explicit online egress approval')
        if self.notifications_live_delivery_enabled:
            raise ValueError('External notification delivery is unavailable in NOC-96; explicit future provider/security approval required')
        if self.notifications_worker_enabled and (not self.offline_mode or self.app_env!='staging'):
            raise ValueError('Mock notification worker requires offline staging')
        return self


    @model_validator(mode="after")
    def powercode_isolation(self):
        if self.powercode_live_enabled:
            raise ValueError("Live Powercode requires separately validated API/schema mappings; unavailable in NOC-95")
        if self.powercode_fixture_enabled and (not self.offline_mode or self.app_env != "staging"):
            raise ValueError("Powercode fixtures require offline staging")
        if self.powercode_native_enabled and (self.offline_mode or not self.integrations_admin_approved
            or not self.customer_pii_encryption_enabled or not self.powercode_allowed_origins.strip()
            or not self.powercode_allowed_addresses.strip()):
            raise ValueError("Native read-only Powercode requires explicit online authorization, origin/IP allowlists and canonical encryption")
        return self

    secret_key: str = Field(repr=False,exclude=True)
    access_token_expire_minutes: int = Field(15,ge=1,le=30)
    database_url: str = Field(repr=False,exclude=True)
    redis_url: str = DEFAULT_REDIS_URL
    admin_username: str = "admin"
    admin_password: str = Field(repr=False,exclude=True)
    admin_email: str = "admin@nwohiobb.local"
    uisp_base_url: str = ""
    uisp_token: SecretStr = SecretStr("")
    uisp_token_file: str = Field(default="",repr=False,exclude=True)
    mikrotik_password_file: str = Field(default="",repr=False,exclude=True)
    uisp_enabled: bool = False
    uisp_servers_enabled: bool = False
    uisp_allowed_origins: str = ""
    integrations_admin_approved: bool = False
    mikrotik_enabled: bool = False
    mikrotik_base_url: str = ""
    mikrotik_native_config_file: str = Field(default="",repr=False,exclude=True)
    mikrotik_native_registry_file: str = Field(default="",repr=False,exclude=True)
    mikrotik_allowed_origins: str = ""
    mikrotik_username: str = ""
    mikrotik_password: SecretStr = SecretStr("")
    mikrotik_device_id: int | None = Field(default=None, ge=1)
    mikrotik_sync_interval_seconds: int = 300
    uisp_verify_tls: bool = True
    uisp_sync_interval_seconds: int = 300
    rf_scheduler_enabled: bool = False
    rf_scheduler_spool_dir: str = '/var/lib/nwo-noc/monitoring'
    rf_scheduler_manifest_file: str = Field(default='',repr=False,exclude=True)
    rf_scheduler_concurrency: int = Field(8,ge=1,le=16)
    rf_scheduler_batch_size: int = Field(32,ge=1,le=100)
    # RouterOS sessions at once across all workers; every router still has at most one.
    rf_scheduler_router_lanes: int = Field(1,ge=1,le=4)
    # Equipment polled one by one. 500 is the largest class the owner approved for
    # qualification on the production host; raise it only after a larger one is qualified.
    rf_scheduler_max_devices: int = Field(500,ge=1,le=1000)
    snmp_standard_enabled: bool = False
    snmp_legacy_v2c_enabled: bool = False
    snmp_legacy_v2c_approved: bool = False
    reachability_icmp_enabled: bool = False
    rf_reliability_policy: dict = Field(default_factory=dict)
    rf_collection_enabled: bool = False
    rf_snmp_enabled: bool = False
    rf_snmp_config_file: str = Field(default='', repr=False, exclude=True)
    rf_radio_thresholds: dict = Field(default_factory=dict)
    rf_microwave_enabled: bool = False
    rf_microwave_config_file: str = Field(default='',repr=False,exclude=True)
    rf_microwave_thresholds: dict = Field(default_factory=dict)
    rf_analytics_projection_enabled: bool = False
    rf_analytics_policy: dict = Field(default_factory=dict)
    rf_explanation_provider: Literal['disabled','local_ollama'] = 'disabled'
    rf_explanation_admin_approved: bool = False
    rf_explanation_model: str = Field(default='local-rf',pattern=r'^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,79}$')
    rf_troubleshooting_temperature_warning_c: float = Field(default=80,ge=40,le=150,allow_inf_nan=False)
    rf_analytics_retention_enabled: bool = False
    rf_analytics_retention_days: int = Field(90,ge=31,le=365)
    rf_analytics_retention_batch: int = Field(1000,ge=1,le=5000)
    rf_collection_min_interval_seconds: int = 300
    rf_collection_max_devices: int = 1000
    rf_history_pruning_enabled: bool = False
    rf_history_retention_days: int = 30
    rf_history_max_delete_per_run: int = 500
    cors_origins: str = "http://localhost:8090"
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore", hide_input_in_errors=True)

    @model_validator(mode="after")
    def validate_production_security(self):
        import os,stat
        from app.services.monitoring_policy import ReliabilityPolicy
        ReliabilityPolicy(**self.rf_reliability_policy)
        if self.rf_scheduler_router_lanes>=self.rf_scheduler_concurrency and self.rf_scheduler_router_lanes>1:
            raise ValueError('RouterOS lanes must leave scheduler capacity for other collectors')
        if (self.snmp_standard_enabled or self.reachability_icmp_enabled) and (self.offline_mode or not self.integrations_admin_approved or not self.rf_scheduler_manifest_file):
            raise ValueError('Standard SNMP and ICMP collectors require explicit online administrator approval and a private manifest')
        if self.snmp_standard_enabled and not self.notifications_vault_key_file:
            raise ValueError('Standard SNMP credentials require the private credential vault key')
        if (self.snmp_legacy_v2c_enabled or self.snmp_legacy_v2c_approved) and not self.snmp_standard_enabled:
            raise ValueError('Legacy SNMPv2c requires the approved standard SNMP collector')
        if self.rf_scheduler_enabled and not ((self.offline_mode and self.app_env=='staging' and self.synthetic_monitoring_enabled) or (not self.offline_mode and self.integrations_admin_approved)):
            raise ValueError('Monitoring scheduler requires offline synthetic staging or explicit online administrator approval')
        from app.services.radio_policy import RadioThresholds
        RadioThresholds(**self.rf_radio_thresholds)
        from app.services.microwave_policy import MicrowaveThresholds
        MicrowaveThresholds(**self.rf_microwave_thresholds)
        from app.services.rf_analytics_policy import AnalyticsPolicy
        AnalyticsPolicy(**self.rf_analytics_policy)
        if self.rf_explanation_provider!='disabled' and (self.offline_mode or not self.rf_explanation_admin_approved):
            raise ValueError('Local explanation requires explicit administrator approval and is forbidden in offline mode')
        if self.rf_microwave_enabled and (self.offline_mode or not self.integrations_admin_approved or not self.rf_microwave_config_file):
            raise ValueError('Microwave activation requires online administrator approval and private configuration')
        if self.rf_snmp_enabled and (self.offline_mode or not self.integrations_admin_approved or not self.rf_snmp_config_file):
            raise ValueError('SNMP RF activation requires online administrator approval and private configuration')
        for field in ("uisp_token","mikrotik_password"):
            path=getattr(self,field+"_file")
            if path:
                if getattr(self,field).get_secret_value():raise ValueError("Use exactly one credential source")
                try:
                    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
                    with os.fdopen(fd) as handle:
                        info=os.fstat(handle.fileno())
                        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size>8192:
                            raise ValueError("Secret files require mode 0400/0600 and bounded regular-file content")
                        value=handle.read(8193).strip()
                        if not value:raise ValueError("Empty secret file")
                        setattr(self,field,SecretStr(value))
                except OSError:raise ValueError("Secret file is unavailable or unsafe") from None
        if self.synthetic_monitoring_enabled and (not self.offline_mode or self.app_env != "staging"):
            raise ValueError("Synthetic monitoring requires offline staging")
        if self.offline_mode:
            if self.uisp_base_url or self.uisp_token.get_secret_value() or self.uisp_enabled or self.uisp_servers_enabled or self.mikrotik_enabled or self.mikrotik_native_config_file or self.mikrotik_native_registry_file or self.mikrotik_base_url or self.mikrotik_password.get_secret_value() or self.rf_collection_enabled or self.rf_history_pruning_enabled:
                raise ValueError("OFFLINE_MODE requires empty UISP settings and RF collection/pruning disabled")
        if self.uisp_servers_enabled and (not self.integrations_admin_approved or not self.uisp_verify_tls or not self.notifications_vault_key_file):
            raise ValueError('UISP servers require host read-only approval, TLS verification and the private existing credential vault')
        if self.uisp_servers_enabled:
            from app.integrations.read_only import origin, IntegrationFailure
            try:origins=[origin(v) for v in self.uisp_allowed_origins.split(',') if v]
            except IntegrationFailure:raise ValueError('Invalid host-approved UISP origin') from None
            if not origins or len(origins)>9 or len(origins)!=len(set(origins)):
                raise ValueError('Explicit unique host-approved UISP origins required')
        if self.uisp_enabled or self.mikrotik_enabled:
            from app.integrations.read_only import ReadPolicy, UISP_PATHS, MIKROTIK_PATHS
            if not self.integrations_admin_approved:
                raise ValueError("Integration activation requires explicit administrator approval")
            if self.uisp_enabled:
                if not self.uisp_verify_tls or not self.uisp_token.get_secret_value():
                    raise ValueError("UISP requires TLS verification and a read-only token")
                ReadPolicy(self.uisp_base_url,tuple(self.uisp_allowed_origins.split(',')),UISP_PATHS,True,True).validate()
            if self.mikrotik_enabled:
                if self.mikrotik_native_registry_file:
                    if (not self.rf_scheduler_enabled or not self.mikrotik_native_registry_file.startswith("/")
                            or self.mikrotik_native_config_file or self.mikrotik_device_id is not None
                            or self.mikrotik_base_url or self.mikrotik_allowed_origins
                            or self.mikrotik_username or self.mikrotik_password.get_secret_value()):
                        raise ValueError("Native fleet requires durable scheduling, one private registry and no single-device or REST credentials")
                elif self.mikrotik_native_config_file:
                    if (not self.rf_scheduler_enabled or self.mikrotik_device_id is None
                            or not self.mikrotik_native_config_file.startswith("/")
                            or self.mikrotik_base_url or self.mikrotik_allowed_origins
                            or self.mikrotik_username or self.mikrotik_password.get_secret_value()):
                        raise ValueError("Native MikroTik requires the durable scheduler, explicit device, private absolute config and no REST credentials")
                else:
                    if not self.mikrotik_username or not self.mikrotik_password.get_secret_value() or self.mikrotik_device_id is None:
                        raise ValueError("MikroTik requires read-only credentials and an explicit inventory device ID")
                    ReadPolicy(self.mikrotik_base_url,tuple(self.mikrotik_allowed_origins.split(',')),MIKROTIK_PATHS,True,True).validate()
        if self.app_env.lower() == "production":
            if not self.uisp_verify_tls:
                raise ValueError("Production requires UISP TLS certificate verification")
            if self.api_docs_enabled:
                raise ValueError("Production API documentation must remain disabled")
            if not self.secret_key.strip() or self.secret_key.startswith("replace-") or len(self.secret_key) < 32:
                raise ValueError("Production SECRET_KEY must be at least 32 characters and not a placeholder")
            if not self.admin_password.strip() or self.admin_password in {"ChangeThisPassword123!", "replace-admin-password"}:
                raise ValueError("Production ADMIN_PASSWORD must not use the example placeholder")
            if "*" in self.cors_origin_list:
                raise ValueError("Production CORS origins must not contain a wildcard")
        return self

    @property
    def cors_origin_list(self):
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

settings = Settings()
