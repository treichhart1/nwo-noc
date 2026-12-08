# Support operator handbook

## Readiness and setup

Keep native AI, SMS/email/Slack and public ingress disabled until separately authorized. Configure dedicated support senders, verified callbacks, provider registration and independent recipient allowlists through existing provider administration. A support-policy approval never authorizes a provider or host. Emergency shutdown invalidates policy authorization while verified STOP processing remains available.

Open Customer Communications → Customer support center. Inbox filters operate on canonical tickets; New is legacy `open`. Use assignment, state, page search and the explicit page-local outage filter. Lists are bounded; use next/previous pages. The technician view does not broaden permissions. SMS-linked sessions may also have website history. Stored-session counts include unverified admission/handoff placeholders and are not unique customer counts; channel message counts use canonical accepted input events.

Choose a ticket and review its current service association, freshness, incident evidence and reported troubleshooting. Unavailable source data does not prove a working connection. Never promise restoration from closure or absence of monitoring. Customers can request individual help during a shared incident; confirmation reuses an existing open service ticket rather than making one per session.

## Assignment and lifecycle

Assign only active support staff. Record a reason for every review. All updates bind the current revision and an idempotency key. If another operator changed the ticket, reload and review; do not blindly retry new content. High priority requires administrator review. Technicians can update only their assigned tickets and cannot close, reassign or raise priority to high.

Transitions: New→assigned/in-progress/waiting/resolved/administratively closed; assigned/in-progress/waiting→reviewed waiting/visit/resolved/closed; resolved→closed/reopened; closed→explicitly reopened. Scheduled visits require an assignee and a future timezone-aware timestamp. Resolution/closure requires a category. A reopened closed service ticket is rejected when another canonical ticket is already open. No state transition changes billing or equipment.

Internal notes are encrypted. Prepared customer updates are **not sent or published by a ticket transition**. Existing private conversation controls record customer-visible replies or queue separately reviewed SMS/email. For a long-expired session, independently reverify the customer; never extend capabilities by editing timestamps. Unverified callback requests require staff identity review before account-specific assistance and must never be guessed into an account.

## Follow-up and channels

Prepare ticket confirmation, assignment, visit scheduling, reviewed incident update or resolution wording in the ticket. Open the verified conversation, take human ownership, review exact text and explicitly choose the delivery channel. Website recording, SMS and email are independent actions. Email requires separate verified `support` purpose permission through Unified Communications; OTP delivery never creates that permission. Current provider/host approval, encrypted credentials, registered address, suppressions, budgets, expiry and recipient allowlists are rechecked at submission. Uncertain acceptance stays quarantined; never recreate a message to bypass reconciliation.

After verifying by SMS, the exact commands `CONFIRM RESOLUTION` and `REOPEN TICKET` use this same ticket engine; ordinary statements are not silently treated as ticket actions. Customer resolution confirmation is an explicit verified message, not inferred from inactivity. Reopening preserves the ticket reference and history. Optional satisfaction is customer-reported, not a validated quality or AI-effectiveness score. Follow-up does not require marketing consent, but actual messaging still requires applicable channel/purpose permission.

## Availability and knowledge

Configure timezone, each weekday/weekend's opening/closing hours and ISO holiday dates. Enable the reviewed schedule explicitly, then reapprove that exact policy revision. Choose approved guidance or staff review outside office hours. Next opening metadata is unsent follow-up preparation, not a promised call time. Human-review-only hours suppress model requests before AI budget reservations or provider I/O. An optional confirmed-incident rule flags after-hours staff review without raising ticket priority, dispatching help or sending an operator message. If no opening is configured in the bounded lookahead, it remains unknown. Emergency text is safety routing, never an automated dispatch or priority change.

Use Maintenance and Documentation to draft, version, scan and approve company support documents. Support knowledge approval creates an immutable, bounded customer-safe text revision. Cite an approved clean document ID where appropriate; draft/quarantined/deleted sources are rejected. Source text is not automatically copied or published. Models can only select approved response IDs; additional reference topics are not evidence that a model can answer arbitrary questions.

## Operator notifications and metrics

An administrator can prepare an operator notification review from a current support source. Slack uses its existing native draft/approval path. SMS and email use the same canonical plan store but remain explicitly blocked review-only drafts with no recipients or deliveries until a separately verified staff recipient/purpose contract exists. The generic approval endpoint rejects these held drafts. Supported sources: open ticket, human-requested/verification-limited conversation, failed/uncertain support delivery and rate-limited inbound event. Existing Slack channel routing, source fingerprint, cooldown, staff authorization and emergency-disable gates remain authoritative. No SMS/email approval is implied. Staff SMS/email addressing cannot be invented using fake customer records; operator recipient policy still requires review.

Dashboard durations use actual recorded customer-visible staff reply and reviewed resolution timestamps; legacy records without timestamps remain unavailable. Human-reviewed resolution does not mean independently proven physical repair. AI reservations are not completed calls; cost caps are estimates, not provider bills. Problem counts are explicitly bounded to500 decrypted records; tower associations use canonical service mappings. Missing service-area or abuse denominators remain unavailable.

For encrypted-content errors preserve ciphertext and keys, retain audit evidence, and follow the existing encrypted backup/restore procedure. Do not delete failed messages, rewrite append-only history or clear suppressions. Native Powercode remains blocked pending authoritative documentation. Production remains NO-GO.
