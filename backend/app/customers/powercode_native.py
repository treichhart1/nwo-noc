"""Installed-profile read-only synchronization into existing canonical records."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import select, or_, update, func
from app.customers import powercode_service as shared, private_fields
from app.customers.models import CustomerAccount, CustomerService, CustomerSyncRun, CustomerSyncState
from app.customers.powercode_models import PowercodeConnection, PowercodeObservation, PowercodeServiceHistory
from app.customers.powercode_projection import source_id, normalize_speeds, reconcile_rows, minimize, compare_id_sets
from app.customers.powercode_snapshot import inventory, ticket_pages
from app.signup import crypto
from app.integrations.read_only import IntegrationFailure
from app.customers.powercode_evidence import digest as evidence_digest, read as read_observation


def operational_text(value):
    if value is not None and (not isinstance(value,str) or len(value)>8192):
        raise IntegrationFailure('invalid_response')
    return value


def private_store_ready(db):
    if not private_fields.enabled():
        raise ValueError('Canonical private-field encryption must be enabled and migrated before native synchronization')
    private_fields.key()
    crypto.master()
    from app.notifications.sms_identity import contact_hash
    contact_hash('+15555550123')  # Validate the existing independent callback identity key.
    if private_fields.remaining_plaintext(db):
        raise ValueError('Complete the bounded offline private-field backfill before native synchronization')


def observation(db, connection, kind, ident, payload, at, *, evidence_kind='candidate_unverified'):
    if evidence_kind not in {'candidate_unverified', 'fixture', 'native_read'}:
        raise IntegrationFailure('invalid_response')
    key = (connection.source_key, kind, str(ident))
    item = db.get(PowercodeObservation, key)
    if item is None:
        item = PowercodeObservation(source_key=key[0], kind=kind, external_id=key[2])
        crypto.initialize(item, payload)
        item.review_state = 'unreviewed'
        db.add(item)
    else:
        if kind in {'equipment','site'} and read_observation(item)!=payload:
            item.device_id,item.site_id=None,None
            item.review_state='source_changed_review_required'
            item.reviewed_by,item.reviewed_at=None,None
        if kind=='ticket':
            old=read_observation(item)
            keys=('Summary','Description','Category','Type','CustomerID')
            if any(old.get(k)!=payload.get(k) for k in keys):
                item.classification,item.reviewed_at,item.reviewed_by=None,None,None
                item.review_state='unreviewed'
                item.ticket_key=None
        item.pii_ciphertext = crypto.seal(item, payload)
    item.digest = evidence_digest(item,payload)
    item.observed_at = at
    item.evidence_kind = evidence_kind
    return item


def apply_candidate(db, connection, snapshot, tickets, *, at=None, evidence_kind='candidate_unverified'):
    """Caller owns authorization, advisory lock and atomic transaction.

    An Active-only view is additive. Missing rows never cause tombstones. No
    operator mappings, consent, financial values or local ticket states change.
    """
    private_store_ready(db)
    if not connection.source_key:
        raise ValueError('Reviewed stable source identity required')
    # Enforce minimization at the persistence boundary, even for an internal caller.
    snapshot = {**snapshot,
        'accounts': minimize('/uapi/customer/byStatus', snapshot['accounts']),
        'directory': minimize('/uapi/customer/customers', {'customers': snapshot['directory']})['customers'],
        'equipment': minimize('/uapi/equipment/equipments', {'equipment': snapshot['equipment']})['equipment'],
        'sites': minimize('/uapi/network/sites', {'sites': snapshot['sites']})['sites']}
    if tickets is not None:
        tickets = minimize('/uapi/tickets/tickets', {'tickets': tickets})['tickets']
    at = at or datetime.now(timezone.utc)
    source = connection.source_key
    snapshot_id = 'native:' + str(uuid4())
    directories = reconcile_rows(snapshot['directory'], 'id')
    accounts = reconcile_rows(snapshot['accounts'], 'CustomerID')
    missing=db.execute(update(PowercodeObservation).where(PowercodeObservation.source_key==source,
        PowercodeObservation.kind=='customer',PowercodeObservation.external_id.not_in(list(accounts['variants']))
        ).values(review_state='not_observed_latest_snapshot')).rowcount
    counts = {'customers': 0, 'services': 0, 'association_review': 0,
        'tickets': len(tickets) if tickets is not None else (connection.native_state or {}).get('counts', {}).get('tickets')}
    canonical, seen_assignments, seen_packages = {}, {}, {}
    snapshot['id_comparison'] = compare_id_sets(accounts, directories)
    assignment_owners={}
    for customer_id,variants in accounts['variants'].items():
        for variant in variants:
            for assignment in variant.get('services') or []:
                assignment_id=source_id(assignment.get('ID'))
                previous=assignment_owners.setdefault(assignment_id,customer_id)
                if previous!=customer_id:
                    raise IntegrationFailure('invalid_response')
    # Directory-only identities are retained privately for reconciliation, never
    # promoted to canonical accounts without an authoritative account record.
    for ident in snapshot['id_comparison']['directory_only']:
        item=observation(db,connection,'directory',ident,{'variants':directories['variants'][ident]},at,evidence_kind=evidence_kind)
        item.review_state='missing_account_record'
    for ident, variants in accounts['variants'].items():
        item = observation(db, connection, 'customer', ident, {'variants': variants, 'directory': directories['variants'].get(ident, [])}, at, evidence_kind=evidence_kind)
        options = directories['variants'].get(ident, [])
        if len(variants) != 1 or len(options) != 1:
            item.review_state = 'conflicting_source_records' if variants and options else 'missing_directory_record'
            counts['association_review'] += 1
            continue
        account, directory = variants[0], options[0]
        # byStatus is explicitly queried with Active. Only the directory's
        # observed textual status has a verified representation; the account's
        # raw Status may be an untyped vendor ID and is not guessed here.
        if directory.get('status')!='Active':
            item.review_state='account_status_review_required'
            counts['association_review']+=1
            continue
        for key in ('FirstName','LastName','CompanyName'):
            operational_text(account.get(key))
        for key in ('name','phone','email','address'):
            operational_text(directory.get(key))
        # A prior reviewed link survives refresh; names/IPs never establish one.
        customer = db.get(CustomerAccount, item.customer_id) if item.customer_id else db.scalar(
            select(CustomerAccount).where(CustomerAccount.external_id == f'pc:{source}:{ident}'))
        if customer is None:
            terms = []
            if directory.get('phone'):
                terms.append(CustomerAccount.phone == directory['phone'])
            if directory.get('email'):
                terms.append(private_fields.email_match(CustomerAccount.email, CustomerAccount.email_identity, directory['email']))
            possible = db.scalar(select(CustomerAccount.id).where(or_(*terms)).limit(1)) if terms else None
            if possible:
                item.review_state = 'canonical_association_required'
                counts['association_review'] += 1
                continue
            customer = CustomerAccount(external_id=f'pc:{source}:{ident}', source_updated_at=at, last_synced_at=at)
            db.add(customer)
            db.flush()
        previous_phone = customer.phone
        customer.name = account.get('CompanyName') or ' '.join(str(account.get(k) or '') for k in ('FirstName', 'LastName')).strip() or directory.get('name')
        customer.phone, customer.email = directory.get('phone'), directory.get('email')
        if previous_phone != customer.phone:
            customer.sms_consent = 'unknown'
        customer.last_synced_at = at
        item.customer_id, item.review_state = customer.id, 'source_identity'
        canonical[ident] = customer.id
        counts['customers'] += 1
        assignments = account.get('services') or []
        assignments = reconcile_rows(assignments, 'ID')
        for assignment_id, rows in assignments['variants'].items():
            evidence = observation(db, connection, 'assignment', assignment_id, {'variants': rows}, at, evidence_kind=evidence_kind)
            evidence.customer_id = customer.id
            if len(rows) != 1:
                evidence.review_state = 'conflicting_source_records'
                continue
            row = rows[0]
            prior = seen_assignments.get(assignment_id)
            if prior is not None and prior != (ident, row):
                raise IntegrationFailure('invalid_response')
            seen_assignments[assignment_id] = (ident, row)
            if source_id(row.get('CustomerID')) != ident:
                raise IntegrationFailure('invalid_response')
            package = row.get('service') or {}
            if not isinstance(package, dict):
                raise IntegrationFailure('invalid_response')
            package_id = source_id(row.get('ServiceID'))
            if package.get('ID') is not None and source_id(package['ID']) != package_id:
                raise IntegrationFailure('invalid_response')
            if package_id in seen_packages and seen_packages[package_id] != package:
                raise IntegrationFailure('invalid_response')
            seen_packages[package_id] = package
            observation(db, connection, 'package', package_id, package, at, evidence_kind=evidence_kind)
            if package.get('Type') != 'Monthly Internet' and not (package.get('Type')=='Monthly' and package.get('internetInfo')):
                evidence.review_state = 'non_internet_billing_item' if package.get('Type') in {'Referral Discount','VoIP'} else 'unverified_service_kind'
                continue
            external = f'pc:{source}:assignment:{assignment_id}'
            service = db.get(CustomerService, evidence.service_id) if evidence.service_id else db.scalar(
                select(CustomerService).where(CustomerService.external_id == external))
            if service is None and customer.external_id != f'pc:{source}:{ident}':
                evidence.review_state = 'canonical_service_association_required'
                counts['association_review'] += 1
                continue
            previous_status = service.status if service else None
            if service is None:
                service = CustomerService(external_id=external, customer_id=customer.id, status='unknown',
                    service_type='unknown', source_updated_at=at, last_synced_at=at)
                db.add(service)
            elif service.customer_id != customer.id:
                raise IntegrationFailure('invalid_response')
            billing = str(row.get('BillingStatus'))
            mapped = (connection.native_options or {}).get('reviewed_billing_status', {}).get(billing)
            if mapped not in {None, 'active', 'suspended', 'disconnected', 'unknown'}:
                raise IntegrationFailure('configuration_invalid')
            service.status = mapped or 'unknown'
            service.package_id = f'pc:{source}:package:{package_id}'
            service.plan = str(package.get('ISPDescription') or package.get('Discription') or '')[:120] or None
            # The compact directory supplies an account address, not a verified
            # location for each service on a multi-service account. Preserve a
            # reviewed service address; new service locations remain unknown.
            options = connection.native_options or {}
            speeds = normalize_speeds(package.get('internetInfo') or {}, approved_unit=options.get('configured_unit'),
                approved_maxin_direction=options.get('maxin_direction'), approved_advertised_unit=options.get('advertised_unit'))
            configured = speeds['configured_mbps'] or {}
            service.download_mbps = float(configured['down']) if configured.get('down') is not None else None
            service.upload_mbps = float(configured['up']) if configured.get('up') is not None else None
            service.source_refs = {**(service.source_refs or {}), 'powercode': {'source': source, 'customer_id': ident,
                'assignment_id': assignment_id, 'package_id': package_id, 'speed_basis': 'configured_sustained',
                'observed_at': at.isoformat()}}
            service.last_synced_at = at
            if previous_status != service.status:
                service.source_updated_at = at
            db.flush()
            if previous_status != service.status:
                db.add(PowercodeServiceHistory(service_id=service.id, previous_status=previous_status,
                    status=service.status, snapshot_id=snapshot_id, source_updated_at=at))
            evidence.service_id, evidence.review_state = service.id, 'source_identity'
            counts['services'] += 1
    for kind, rows in (('equipment', snapshot['equipment']), ('site', snapshot['sites'])):
        for ident, variants in reconcile_rows(rows, 'id')['variants'].items():
            observation(db, connection, kind, ident, {'variants': variants}, at, evidence_kind=evidence_kind)
    for ticket in tickets or []:
        item = observation(db, connection, 'ticket', source_id(ticket.get('TicketID')), ticket, at, evidence_kind=evidence_kind)
        customer_id = ticket.get('CustomerID')
        item.customer_id = canonical.get(str(customer_id)) if customer_id is not None else None
    # Aggregate state contains no names, contact fields, ticket content or raw IDs.
    connection.native_state = {**(connection.native_state or {}), 'last_success': at.isoformat(),
        'inventory_refresh_required':False,
        'last_error': None, 'counts': counts, 'directory_rows': len(snapshot['directory']),
        'directory_unique': directories['unique_ids'], 'duplicate_directory_rows': directories['excess_rows'],
        'account_only_count': len(snapshot['id_comparison']['account_only']),
        'directory_only_count': len(snapshot['id_comparison']['directory_only']),
        'equipment_count': len(snapshot['equipment']), 'site_count': len(snapshot['sites']), 'evidence_kind': evidence_kind,
        'not_observed_latest_snapshot':missing}
    return counts


def synchronize(db, user, reader):
    shared.admin(user)
    shared.lock(db)
    connection = db.get(PowercodeConnection, 1)
    if connection is None or connection.emergency_disabled or connection.auth_method != 'powercode_v2_key_only':
        raise PermissionError('Reviewed enabled installed profile required')
    private_store_ready(db)
    snapshot = inventory(reader)
    # Recheck authorization after all reads and before any durable change.
    if reader.authorization_check is not None:
        reader.authorization_check()
    result = apply_candidate(db, connection, snapshot, None, evidence_kind=reader.evidence_kind)
    state = db.get(CustomerSyncState, 'powercode-native')
    if state is None:
        state = CustomerSyncState(provider='powercode-native')
        db.add(state)
    state.status, state.last_attempt_at, state.last_success_at = 'completed', datetime.now(timezone.utc), datetime.now(timezone.utc)
    state.last_count, state.last_error = result['customers'], None
    db.add(CustomerSyncRun(mode='native_read_only', status='completed', received=len(snapshot['accounts']),
        reconciled=result['customers']))
    shared.audit(db, user, 'native_snapshot_reconciled')
    return result


def synchronize_tickets(db, user, reader):
    """Inclusive server-local cursor with overlap; no ticket lifecycle writes."""
    from app.customers.powercode_snapshot import advance_ticket_cursor
    shared.admin(user)
    shared.lock(db)
    connection = db.get(PowercodeConnection, 1)
    private_store_ready(db)
    if not connection or connection.emergency_disabled or not connection.source_key:
        raise IntegrationFailure('disabled')
    zone = (connection.native_options or {}).get('server_timezone')
    started = datetime.now(timezone.utc)
    previous = (connection.native_state or {}).get('ticket_cursor')
    rows = ticket_pages(reader, updated_since=previous, server_timezone=zone)
    if reader.authorization_check is not None:
        reader.authorization_check()
    customers = dict(db.execute(select(PowercodeObservation.external_id, PowercodeObservation.customer_id).where(
        PowercodeObservation.source_key==connection.source_key, PowercodeObservation.kind=='customer')).all())
    for row in rows:
        item = observation(db, connection, 'ticket', source_id(row.get('TicketID')), row, started, evidence_kind=reader.evidence_kind)
        item.customer_id = customers.get(str(row.get('CustomerID')))
    cursor,cursor_status=advance_ticket_cursor(rows,zone,previous,started)
    db.flush()
    cached_count=db.scalar(select(func.count()).select_from(PowercodeObservation).where(
        PowercodeObservation.source_key==connection.source_key,PowercodeObservation.kind=='ticket'))
    connection.native_state = {**(connection.native_state or {}), 'ticket_cursor': cursor,
        'ticket_last_success': started.isoformat(), 'last_ticket_batch_count': len(rows),'ticket_cursor_status':cursor_status,
        'counts':{**(connection.native_state or {}).get('counts',{}),'tickets':cached_count}}
    shared.audit(db, user, 'native_tickets_reconciled')
    return {'updated_tickets': len(rows), 'local_ticket_states_changed': False}


def synchronize_equipment(db, user, reader, customer_id):
    shared.admin(user)
    shared.lock(db)
    private_store_ready(db)
    connection = db.get(PowercodeConnection, 1)
    identity = source_id(customer_id)
    customer = db.get(PowercodeObservation, (connection.source_key, 'customer', identity)) if connection else None
    if not customer or customer.customer_id is None or connection.emergency_disabled:
        raise ValueError('Reviewed source customer association required')
    rows = minimize('/uapi/customer/equipment/equipment', reader.payload('/uapi/customer/equipment/equipment', params={'customerID': identity}))
    if reader.authorization_check is not None:
        reader.authorization_check()
    item = observation(db, connection, 'customer_equipment', identity, {'equipment': rows}, datetime.now(timezone.utc), evidence_kind=reader.evidence_kind)
    item.customer_id = customer.customer_id
    return {'customer_equipment_records': len(rows), 'automatic_associations': False,
        'nested_relationships': 'unavailable_until_response_schema_verified'}
