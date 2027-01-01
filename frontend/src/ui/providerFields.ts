import {ConfigField} from './StructuredConfiguration'
export const smsFields=(provider:string):ConfigField[]=>[
 {key:'sender',label:'Registered sending number',required:true,pattern:'\\+[1-9][0-9]{7,14}'},
 {key:'approved_senders',label:'Approved sending numbers',kind:'list',required:true},
 {key:'support_senders',label:'Approved support business numbers (separate from notification sender)',kind:'list'},
 {key:'support_help_response',label:'HELP response ownership (verify provider configuration first)',options:['provider_managed','noc_reviewed']},
 {key:'account_sid',label:provider==='twilio'?'Twilio Account SID':'Telnyx organization UUID',required:true},
 {key:'service_id',label:provider==='twilio'?'Messaging Service SID':'Messaging Profile UUID',required:true},
 {key:'callback_url',label:'Isolated HTTPS callback URL',required:true,pattern:'https://.+',help:'Use /callbacks/sms/'+provider+'; never a private administrator route.'},
 {key:'registration_reference',label:'Sender registration evidence',required:true},
 {key:'recipient_allowlist',label:'Approved synthetic test recipients',kind:'list'},
 {key:'categories',label:'Approved message categories',kind:'list',required:true,help:'Only documented operational categories; no promotional content.'},
 {key:'currency',label:'Cost currency',options:['USD'],required:true},
 {key:'price_per_segment_microunits',label:'Estimated cost per segment (microunits; blank unknown)',kind:'number',min:1},
 {key:'daily_limit_microunits',label:'Daily spending limit (microunits)',kind:'number',min:0},
 {key:'monthly_limit_microunits',label:'Monthly spending limit (microunits)',kind:'number',min:0},
 {key:'callbacks_enabled',label:'Verified callback deployment configured',kind:'boolean'},
 {key:'enabled',label:'Enable configured provider (live authorization remains separate)',kind:'boolean'},
]
export const smsSecrets=(provider:string):ConfigField[]=>provider==='twilio'?[
 {key:'api_key_sid',label:'Twilio API Key SID',kind:'password',required:true},
 {key:'api_key_secret',label:'Twilio API Key secret',kind:'password',required:true},
 {key:'webhook_auth_token',label:'Twilio webhook auth token',kind:'password',required:true},
]:[{key:'api_key',label:'Telnyx API key',kind:'password',required:true},{key:'webhook_public_key',label:'Telnyx webhook Ed25519 public key',kind:'password',required:true}]
export const slackFields:ConfigField[]=[
 {key:'mode',label:'Slack transport',options:['webhook','bot'],required:true},
 {key:'workspace_id',label:'Approved workspace ID',required:true,pattern:'T[A-Z0-9]{8,31}'},
 {key:'app_id',label:'Approved Slack application ID',required:true,pattern:'A[A-Z0-9]{8,31}'},
 {key:'bot_user_id',label:'Bot user ID (required for bot mode)'},
 {key:'dashboard_origin',label:'Private dashboard HTTPS origin',required:true,pattern:'https://.+'},
 {key:'registration_reference',label:'Workspace acceptance reference',required:true},
 {key:'approved_channels',label:'Approved channel IDs',kind:'list',required:true},
 {key:'test_channels',label:'Approved test channel IDs',kind:'list'},
 ...['default','critical','maintenance','rf','technician'].map(key=>({key:'channels.'+key,label:key[0].toUpperCase()+key.slice(1)+' channel ID',required:true})),
 {key:'minimum_severity',label:'Minimum alert severity',options:['info','warning','critical'],required:true},
 {key:'cooldown_seconds',label:'Alert cooldown in seconds',kind:'number',min:60,max:86400},
 {key:'max_per_minute',label:'Maximum submissions per minute',kind:'number',min:1,max:60},
 {key:'max_per_hour',label:'Maximum submissions per hour',kind:'number',min:1,max:2000},
 {key:'interactions_enabled',label:'Verified interaction gateway configured (bot mode only)',kind:'boolean'},
 {key:'history_enabled',label:'Authorized history reconciliation configured',kind:'boolean'},
 {key:'enabled',label:'Enable configuration (live authorization remains separate)',kind:'boolean'},
]
export const slackSecrets=(mode:string,channels:string[]):ConfigField[]=>[
 {key:'signing_secret',label:'Slack signing secret',kind:'password',required:true},
 ...(mode==='bot'?[{key:'bot_token',label:'Approved bot token',kind:'password' as const,required:true}]:channels.map(channel=>({key:'webhooks.'+channel,label:'Webhook for '+channel,kind:'password' as const,required:true}))),
]
export const emailSecrets=(provider:string):ConfigField[]=>provider==='sendgrid'?[
 {key:'api_key',label:'SendGrid API key',kind:'password',required:true},
 {key:'webhook_public_key',label:'SendGrid Event Webhook public key (base64 DER)',kind:'password',required:true},
]:[{key:'username',label:'SMTP authentication username',kind:'password',required:true},{key:'password',label:'SMTP authentication password',kind:'password',required:true}]

export const slackEventFields:ConfigField[]=[{"key": "routing.application_health", "label": "Application health route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.application_review", "label": "Application review route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.backhaul_outage", "label": "Backhaul outage route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.backup_failure", "label": "Backup failure route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.cancellation_request", "label": "Cancellation request route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.cancellation_unresolved", "label": "Cancellation unresolved route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.collector_failure", "label": "Collector failure route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.compliance_deadline", "label": "Compliance deadline route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.congestion", "label": "Congestion route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.core_outage", "label": "Core outage route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.equipment_return_overdue", "label": "Equipment return overdue route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.fiber_outage", "label": "Fiber outage route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.incident_closed", "label": "Incident closed route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.incident_update", "label": "Incident update route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.installation", "label": "Installation route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.installation_completed", "label": "Installation completed route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.installation_overdue", "label": "Installation overdue route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.installation_scheduled", "label": "Installation scheduled route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.low_battery", "label": "Low battery route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.maintenance", "label": "Maintenance route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.ospf_failure", "label": "Ospf failure route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.overdue_maintenance", "label": "Overdue maintenance route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.power_failure", "label": "Power failure route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.quote_approval", "label": "Quote approval route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.recovery", "label": "Recovery route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.recovery_failure", "label": "Recovery failure route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.retention_review", "label": "Retention review route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.rf_degradation", "label": "Rf degradation route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.sector_outage", "label": "Sector outage route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.signup", "label": "Signup route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.suspected_interference", "label": "Suspected interference route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.technician_assignment", "label": "Technician assignment route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.temperature", "label": "Temperature route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.tower_churn", "label": "Tower churn route", "options": ["default", "critical", "maintenance", "rf", "technician"]}, {"key": "routing.tower_outage", "label": "Tower outage route", "options": ["default", "critical", "maintenance", "rf", "technician"]}]

export const pushoverFields:ConfigField[]=[
 {key:'recipients.primary.user_id',label:'NOC user ID of the primary recipient',kind:'number',min:1,required:true,help:'Each recipient is one reviewed staff member. Use the advanced editor for more recipients or a delivery group.'},
 {key:'recipients.backup.user_id',label:'NOC user ID of the backup recipient',kind:'number',min:1},
 {key:'routes.critical',label:'Critical alert recipient name',required:true,help:'primary, backup, or a name added in the advanced editor.'},
 {key:'routes.warning',label:'Warning recipient name',required:true},{key:'routes.info',label:'Information and recovery recipient name',required:true},
 {key:'dashboard_origin',label:'Private NOC HTTPS origin',required:true,pattern:'https://.+'},
 {key:'registration_reference',label:'Pushover application approval evidence',required:true},
 {key:'minimum_severity',label:'Minimum Pushover severity',options:['info','warning','critical'],required:true},
 {key:'critical_priority',label:'Critical alert priority (2 repeats until acknowledged)',kind:'number',min:1,max:2},
 {key:'retry_seconds',label:'Repeat an unacknowledged alarm every (seconds)',kind:'number',min:30,max:10800},
 {key:'expire_seconds',label:'Stop repeating after (seconds, at most 50 repeats)',kind:'number',min:30,max:10800},
 {key:'cooldown_seconds',label:'Pushover cooldown in seconds',kind:'number',min:60,max:86400},
 {key:'max_per_hour',label:'Maximum Pushover submissions per hour',kind:'number',min:1,max:1000},
 {key:'on_call_enabled',label:'Notify the on-call technician for escalated support tickets',kind:'boolean'},
 {key:'enabled',label:'Enable Pushover configuration (live authorization remains separate)',kind:'boolean'},
]
export const pushoverSecrets=(recipients:string[]):ConfigField[]=>[
 {key:'application_token',label:'Pushover application token',kind:'password',required:true},
 ...recipients.map(name=>({key:'recipient_keys.'+name,label:'Pushover user or group key for '+name,kind:'password' as const,required:true})),
]
