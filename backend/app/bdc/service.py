from .errors import ReviewError

"""Private bounded BDC review transactions; no FCC/provider/network transport."""
import base64
import csv
import hashlib
import io
import json
import math
import re
import zipfile
from collections import defaultdict
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy import select, func, text
from app.core.config import settings
from app.models.entities import AuditLog, Site, Sector, NetworkLink
from app.customers.models import CustomerService
from app.signup import crypto
from app.maintenance_ops.models import Document, Version
from app.maintenance_ops.service import trusted_clean
from app.planning.models import Job
from .models import (
    Company,
    Regulation,
    Fabric,
    Location,
    Tract,
    Period,
    Match,
    Availability,
    Subscription,
    Engineering,
    Snapshot,
    Event,
    Challenge,
)
from . import specs, geometry


def digest(v):
    return hashlib.sha256(
        json.dumps(
            v, sort_keys=True, separators=(",", ":"), default=str, allow_nan=False
        ).encode()
    ).hexdigest()


def synthetic_only():
    if not (
        settings.offline_mode
        and settings.app_env == "staging"
        and settings.synthetic_monitoring_enabled
    ):
        raise ReviewError("Synthetic data requires offline staging")


def audit(db, u, action, result):
    db.add(
        AuditLog(
            user_id=u.id,
            action="bdc." + action,
            entity_type="bdc_private",
            entity_id="private",
            details={
                "ids_and_counts_only": True,
                "result_keys": sorted(result.keys())[:12],
            },
        )
    )


def transaction(db, u, b, action, fn, period_id=None):
    db.execute(text("SET LOCAL statement_timeout='10000ms'"))
    db.execute(text("SET LOCAL lock_timeout='3000ms'"))
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(1360001)")):
        raise ReviewError("BDC review busy; retry exact operation")
    key = str(b.operation_key)
    request = digest(
        {"action": action, "period_id": period_id, "body": b.model_dump(mode="json")}
    )
    old = db.scalar(select(Event).where(Event.operation_key == key))
    if old:
        if old.request_digest != request:
            raise ReviewError("Idempotency identity reused for changed input")
        return old.result
    result = fn()
    db.flush()
    db.add(
        Event(
            period_id=period_id,
            operation_key=key,
            request_digest=request,
            action=action,
            result=result,
            actor_id=u.id,
        )
    )
    audit(db, u, action, result)
    return result


def period(db, id, b=None, mutable=False):
    p = db.scalar(select(Period).where(Period.id == id).with_for_update())
    if not p:
        raise LookupError()
    if mutable and (
        p.state != "draft" or (b is not None and p.revision != b.expected_revision)
    ):
        raise ReviewError("Frozen/changed filing; create reviewed revision instead")
    return p


def accessible_fabric(db, id):
    f = db.get(Fabric, id)
    if not f:
        raise LookupError()
    if f.retention_until < date.today():
        raise PermissionError(
            "Fabric license/retention expired; licensed data quarantined"
        )
    return f


def company(db, u, b):
    c = Company(created_by=u.id)
    crypto.initialize(c, b.model_dump(mode="json", exclude={"operation_key", "reason"}))
    db.add(c)
    db.flush()
    return {"id": c.id, "credentials_stored": False}


def create_period(db, u, b):
    if not db.get(Company, b.company_id):
        raise ReviewError("Existing reviewed company profile required")
    f = accessible_fabric(db, b.fabric_id)
    if f.as_of != b.as_of:
        raise ReviewError("Fabric as-of incompatible with filing")
    if b.previous_id:
        previous = period(db, b.previous_id)
        old_company = db.get(Company, previous.company_id)
        new_company = db.get(Company, b.company_id)
        if (
            crypto.unseal(old_company, old_company.pii_ciphertext)["provider_id"]
            != crypto.unseal(new_company, new_company.pii_ciphertext)["provider_id"]
        ):
            raise ReviewError("Previous filing must belong to the same provider")
        if previous.state != "frozen" or previous.as_of > b.as_of:
            raise ReviewError("Previous immutable filing required")
    existing = db.get(Regulation, specs.SPEC["version"])
    if existing and existing.digest != digest(specs.SPEC):
        raise ReviewError(
            "Regulatory facts changed; register a new specification version"
        )
    if not existing:
        db.add(
            Regulation(
                version=specs.SPEC["version"],
                facts=specs.SPEC,
                digest=digest(specs.SPEC),
            )
        )
        db.flush()
    n = (
        db.scalar(
            select(func.max(Period.revision_number)).where(Period.as_of == b.as_of)
        )
        or 0
    ) + 1
    p = Period(
        as_of=b.as_of,
        revision_number=n,
        format=b.format,
        company_id=b.company_id,
        fabric_id=b.fabric_id,
        spec_version=specs.SPEC["version"],
        deadline=specs.deadline(b.as_of),
        deadline_source=specs.SOURCES["calendar"],
        previous_id=b.previous_id,
        created_by=u.id,
    )
    db.add(p)
    db.flush()
    return {
        "id": p.id,
        "revision": p.revision,
        "deadline": p.deadline.isoformat(),
        "deadline_adjustments_not_inferred": True,
    }


def review_period(db, p, b):
    expected = b.subscription_scope
    if (
        (p.as_of >= date(2026, 12, 31) and expected != "mass_market_broadband_2026")
        or not b.current_sources_reviewed
        or not b.fabric_period_verified
    ):
        raise ReviewError(
            "Review applicable current FCC rules, Fabric period and subscription scope"
        )
    if b.adjustment_date:
        if not b.adjustment_notice or not re.match(
            r"^https://([A-Za-z0-9-]+\.)*(fcc\.gov|govinfo\.gov|federalregister\.gov)/",
            b.adjustment_notice,
        ):
            raise ReviewError("Official deadline adjustment notice required")
        if b.adjustment_date < p.as_of:
            raise ReviewError("Invalid adjusted deadline")
        p.deadline = b.adjustment_date
        p.deadline_source = b.adjustment_notice
    p.spec_review = {
        "reference": b.reference,
        "reviewed_by_operator": True,
        "reviewed_on": date.today().isoformat(),
        "subscription_scope": expected,
        "fabric_period_verified": True,
        "change_explanation": b.change_explanation,
    }
    p.revision += 1
    return {
        "id": p.id,
        "revision": p.revision,
        "regulatory_acceptance": "operator-reviewed; not FCC accepted",
    }


def read_csv(content, headers=None, limit=5000):
    if (
        not isinstance(content, str)
        or len(content.encode()) > 8000000
        or "\x00" in content
    ):
        raise ReviewError("Bounded UTF8 CSV required")
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    fields = reader.fieldnames
    if (
        not fields
        or len(fields) != len(set(fields))
        or len(fields) > 50
        or (headers and fields != headers)
    ):
        raise ReviewError("Wrong/duplicate CSV headers; review official specification")
    rows = []
    for row in reader:
        if (
            len(rows) >= limit
            or None in row
            or any(v is None or len(v) > 4000 for v in row.values())
        ):
            raise ReviewError("CSV shape/row budget exceeded")
        rows.append(row)
    return rows


def fabric_preview(b):
    if not b.authorized or b.retention_until < date.today():
        raise ReviewError("Current operator-authorized license/retention required")
    if b.synthetic:
        synthetic_only()
    needed = {
        "location_id",
        "address",
        "unit",
        "latitude",
        "longitude",
        "county",
        "bsl_flag",
    }
    if (
        not needed <= set(b.columns)
        or set(b.columns) - needed
        or len(set(b.columns.values())) != len(b.columns)
    ):
        raise ReviewError(
            "Explicit source dictionary mapping required; no guessed Fabric headers"
        )
    files = []
    if b.encoding == "csv":
        files = [b.content]
    else:
        raw = base64.b64decode(b.content, validate=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos = z.infolist()
            if not 1 <= len(infos) <= 10 or sum(x.file_size for x in infos) > 8000000:
                raise ReviewError("Archive expansion budget exceeded")
            for x in infos:
                if (
                    x.is_dir()
                    or "/" in x.filename
                    or "\\" in x.filename
                    or x.filename.startswith(".")
                    or not x.filename.lower().endswith(".csv")
                    or x.flag_bits & 1
                    or (x.external_attr >> 16) & 0o170000 == 0o120000
                    or x.file_size > 100 * max(x.compress_size, 1)
                ):
                    raise ReviewError("Unsafe/encrypted/nested/non-CSV archive")
                files.append(z.read(x).decode("utf-8-sig"))
    rows = {}
    duplicates = outside = not_bsl = 0
    for file in files:
        for raw in read_csv(file):
            if not set(b.columns.values()) <= set(raw):
                raise ReviewError("Mapped source column absent")
            r = {key: raw[column].strip() for key, column in b.columns.items()}
            if r["bsl_flag"].lower() not in {"true", "false", "1", "0"}:
                raise ReviewError("Explicit BSL flag required")
            if r["bsl_flag"].lower() in {"false", "0"}:
                not_bsl += 1
                continue
            if not re.fullmatch(r"\d{5}", r["county"]):
                raise ReviewError("County GEOID required")
            if r["county"] not in b.counties:
                outside += 1
                continue
            if not re.fullmatch(r"1\d{9}", r["location_id"]):
                raise ReviewError(
                    "Use supplied ten-digit FCC Fabric Location ID; never generate IDs"
                )
            try:
                r["latitude"] = float(r["latitude"])
                r["longitude"] = float(r["longitude"])
            except (ValueError, TypeError):
                raise ReviewError("Invalid coordinate") from None
            if (
                not math.isfinite(r["latitude"])
                or not math.isfinite(r["longitude"])
                or not (-90 <= r["latitude"] <= 90 and -180 <= r["longitude"] <= 180)
            ):
                raise ReviewError("Invalid geographic coordinates")
            if r["location_id"] in rows:
                if rows[r["location_id"]] != r:
                    raise ReviewError("Conflicting duplicate Fabric Location ID")
                duplicates += 1
            rows[r["location_id"]] = r
            if len(rows) > 5000:
                raise ReviewError(
                    "Regional batch maximum5000; import authorized parts before finalizing version"
                )
    data = b.model_dump(
        mode="json", exclude={"operation_key", "reason", "preview_digest", "content"}
    )
    data["rows"] = list(rows.values())
    data["source_file_sha256"] = hashlib.sha256(
        b.content.encode()
        if b.encoding == "csv"
        else base64.b64decode(b.content, validate=True)
    ).hexdigest()
    return {
        "digest": digest(data),
        "source_file_sha256": data["source_file_sha256"],
        "count": len(rows),
        "duplicates": duplicates,
        "outside_region": outside,
        "non_serviceable": not_bsl,
        "rows": list(rows.values()),
    }


def normalized(address, unit=""):
    return (
        re.sub(r"[^A-Z0-9# ]", "", address.upper()).strip()
        + "|"
        + re.sub(r"[^A-Z0-9# ]", "", unit.upper()).strip()
    )


def address_key(address, unit=""):
    return crypto.digest("bdc_address", normalized(address, unit))


def fabric_import(db, u, b):
    v = fabric_preview(b)
    if b.preview_digest != v["digest"] or not v["rows"]:
        raise ReviewError("Approve exact nonempty preview")
    f = db.scalar(select(Fabric).where(Fabric.version == b.version))
    if f:
        if (
            f.frozen
            or f.complete
            or f.as_of != b.as_of
            or f.counties != b.counties
            or f.license_reference != b.license_reference
            or f.synthetic != b.synthetic
            or f.retention_until != b.retention_until
            or f.source_reference != b.source_reference
            or f.exports_authorized != b.exports_authorized
        ):
            raise ReviewError(
                "Fabric version changed/completed/frozen; create new version"
            )
    else:
        f = Fabric(
            version=b.version,
            as_of=b.as_of,
            license_reference=b.license_reference,
            source_reference=b.source_reference,
            retention_until=b.retention_until,
            counties=b.counties,
            synthetic=b.synthetic,
            exports_authorized=b.exports_authorized,
            created_by=u.id,
        )
        db.add(f)
        db.flush()
    inserted = dupes = 0
    for r in v["rows"]:
        old = db.scalar(
            select(Location).where(
                Location.fabric_id == f.id, Location.location_id == r["location_id"]
            )
        )
        if old:
            if crypto.unseal(old, old.pii_ciphertext) != r:
                raise ReviewError("Existing version contains conflicting record")
            dupes += 1
            continue
        loc = Location(
            fabric_id=f.id,
            location_id=r["location_id"],
            address_key=address_key(r["address"], r["unit"]),
            latitude=r["latitude"],
            longitude=r["longitude"],
            county=r["county"],
        )
        crypto.initialize(loc, r)
        db.add(loc)
        inserted += 1
    return {
        "id": f.id,
        "inserted": inserted,
        "duplicates": dupes,
        "synthetic": f.synthetic,
        "source_digest": v["digest"],
        "source_file_sha256": v["source_file_sha256"],
    }


def fabric_diff(db, a, b):
    fa, fb = accessible_fabric(db, a), accessible_fabric(db, b)
    if fa.counties != fb.counties:
        return {
            "comparable": False,
            "reason": "Regional license scopes differ; absence is not removal",
        }

    def ids(id):
        return set(
            db.scalars(select(Location.location_id).where(Location.fabric_id == id))
        )

    aa, bb = ids(a), ids(b)
    return {
        "comparable": fa.complete and fb.complete,
        "added_count": len(bb - aa),
        "removed_count": len(aa - bb),
        "review_required": True,
    }


def candidates(db, b):
    accessible_fabric(db, b.fabric_id)
    if b.service_id and not db.get(CustomerService, b.service_id):
        raise ReviewError("Canonical service missing")
    exact = list(
        db.scalars(
            select(Location)
            .where(
                Location.fabric_id == b.fabric_id,
                Location.address_key == address_key(b.address, b.unit),
            )
            .limit(21)
        )
    )
    near = []
    if b.latitude is not None and b.longitude is not None:
        near = list(
            db.scalars(
                select(Location)
                .where(
                    Location.fabric_id == b.fabric_id,
                    Location.latitude.between(b.latitude - 0.0005, b.latitude + 0.0005),
                    Location.longitude.between(
                        b.longitude - 0.0007, b.longitude + 0.0007
                    ),
                )
                .limit(21)
            )
        )
    items = {r.id: r for r in [*exact, *near]}
    result = {
        "state": "ambiguous"
        if len(exact) > 1 or (not exact and len(items) > 1)
        else "candidate"
        if items
        else "missing",
        "items": [
            {
                "id": r.id,
                "location_id": r.location_id,
                "address_and_unit_match": r in exact,
                "geographic_match": r in near,
                "latitude": r.latitude,
                "longitude": r.longitude,
            }
            for r in items.values()
        ],
        "automatic_approval": False,
        "bounded": len(items) >= 21,
    }
    result["digest"] = digest(
        {
            "request": b.model_dump(mode="json"),
            "items": sorted(result["items"], key=lambda x: x["id"]),
        }
    )
    return result


def approve_match(db, u, b):
    from .contracts import Candidate

    v = candidates(
        db,
        Candidate(
            fabric_id=b.fabric_id,
            service_id=b.service_id,
            address=b.address,
            unit=b.unit,
            latitude=b.latitude,
            longitude=b.longitude,
        ),
    )
    if b.candidate_digest != v["digest"] or not b.explicit_identity_review:
        raise ReviewError(
            "Review exact matching preview and identity; ambiguous candidates never auto-approved"
        )
    loc = db.get(Location, b.location_id)
    if not loc or loc.fabric_id != b.fabric_id:
        raise ReviewError("Location not in reviewed version")
    if b.confidence != "manual_verified" and b.location_id not in {
        x["id"] for x in v["items"]
    }:
        raise ReviewError("No matching candidate")
    candidate = next((x for x in v["items"] if x["id"] == b.location_id), None)
    if b.confidence == "address_and_unit" and (
        not candidate or not candidate["address_and_unit_match"]
    ):
        raise ReviewError(
            "Exact address/unit confidence requires an actual exact candidate"
        )
    if b.confidence == "geographic_candidate" and (
        not candidate or not candidate.get("geographic_match")
    ):
        raise ReviewError(
            "Geographic confidence requires actual geographic candidate evidence"
        )
    if db.scalar(
        select(Match.id).where(
            Match.fabric_id == b.fabric_id, Match.service_id == b.service_id
        )
    ):
        raise ReviewError("Service already matched; review existing association")
    row = Match(
        fabric_id=b.fabric_id,
        service_id=b.service_id,
        location_id=b.location_id,
        confidence=b.confidence,
        evidence=b.reason,
        approved_by=u.id,
    )
    db.add(row)
    db.flush()
    return {"id": row.id, "ambiguous_review": v["state"] == "ambiguous"}


def documents(db, ids):
    references = []
    if len(ids) != len(set(ids)):
        raise ReviewError("Duplicate document references")
    for id in ids:
        d = db.get(Document, id)
        if not d or d.deleted_at or d.approved_revision is None:
            raise ReviewError("Existing approved private engineering document required")
        version = db.scalar(
            select(Version).where(
                Version.document_id == d.id, Version.number == d.approved_revision
            )
        )
        if not version or not trusted_clean(version):
            raise ReviewError("Approved malware-scanned engineering revision required")
        references.append(
            {"document_id": d.id, "revision": version.number, "sha256": version.sha256}
        )
    return references


def verify_document_revisions(db, references):
    if not references:
        raise ReviewError("Exact approved engineering document revisions missing")
    for r in references:
        d = db.get(Document, r["document_id"])
        v = db.scalar(
            select(Version).where(
                Version.document_id == r["document_id"], Version.number == r["revision"]
            )
        )
        if (
            not d
            or d.deleted_at
            or d.approved_revision != r["revision"]
            or not v
            or v.sha256 != r["sha256"]
            or not trusted_clean(v)
        ):
            raise ReviewError(
                "Engineering evidence changed; review a new filing revision"
            )


def claim(db, u, p, b):
    if b.technology not in specs.TECHNOLOGIES:
        raise ReviewError("Unsupported fixed technology code")
    specs.availability_tier(b.down, b.up)
    e = b.evidence
    if not (
        e.facilities_based
        and e.arrangement == "facilities_based_fixed"
        and e.standard_installation
        and e.installation_business_days <= 10
        and not e.network_extension_required
    ):
        raise ReviewError(
            "Not reportable facilities-based standard installation; resale/mobile/unknown excluded"
        )
    if (
        e.operational_as_of > p.as_of
        or e.observed_on > date.today()
        or e.capacity_mbps < b.down
    ):
        raise ReviewError("Operational cutoff, capacity or evidence insufficient")
    document_revisions = documents(db, e.document_ids)
    if not e.document_ids:
        raise ReviewError(
            "Approved evidence documents required; radius/observed cells alone are insufficient"
        )
    if e.site_id and (
        not db.get(Site, e.site_id) or db.get(Site, e.site_id).status != "active"
    ):
        raise ReviewError("Unknown canonical site")
    if e.sector_id:
        sector = db.get(Sector, e.sector_id)
        if not sector or sector.status != "active" or sector.site_id != e.site_id:
            raise ReviewError("Sector/site mismatch")
    if b.technology in specs.WIRELESS and (not e.site_id or not e.sector_id):
        raise ReviewError("Existing wireless infrastructure associations required")
    if b.technology in {10, 40} and (
        e.route_feet is None
        or e.drop_feet is None
        or e.route_feet > 6600
        or e.drop_feet > 500
    ):
        raise ReviewError(
            "Reviewed qualifying copper/HFC route and drop bounds required; exceptions unsupported"
        )
    if b.technology == 50:
        from app.unified.models import Edge, Node

        if (
            bool(e.fiber_edge_id) == bool(e.fiber_link_id)
            or e.method != "constructed_fiber"
        ):
            raise ReviewError(
                "Select one existing operational unified fiber edge or legacy link"
            )
        if e.fiber_edge_id:
            edge = db.get(Edge, e.fiber_edge_id)
            if (
                not edge
                or edge.technology != "fiber"
                or edge.layer != "physical"
                or edge.state != "installed"
            ):
                raise ReviewError(
                    "Constructed operational unified fiber required; planned routes excluded"
                )
            if any(
                not db.get(Node, id) or db.get(Node, id).state != "installed"
                for id in [edge.a_id, edge.z_id]
            ):
                raise ReviewError("Operational fiber endpoints required")
        else:
            link = db.get(NetworkLink, e.fiber_link_id)
            edge = db.scalar(
                select(Edge).where(Edge.network_link_id == e.fiber_link_id)
            )
            if (
                not link
                or link.link_type != "fiber"
                or link.status not in {"active", "installed"}
                or (edge and edge.state != "installed")
            ):
                raise ReviewError(
                    "Constructed operational canonical fiber required; planned routes excluded"
                )
        if (
            e.route_feet is None
            or e.drop_feet is None
            or e.route_feet > 196000
            or e.drop_feet > 500
        ):
            raise ReviewError(
                "Reviewed OLT-ONT route/drop distances required; exceptions need separate reviewed support"
            )
    if (
        b.technology in specs.WIRELESS
        and p.format == "polygons"
        and (e.method != "reviewed_propagation" or not e.planning_job_id)
    ):
        raise ReviewError(
            "Wireless polygons require reviewed propagation model and supporting data; radius circles are not generated"
        )
    if e.planning_job_id:
        job = db.get(Job, e.planning_job_id)
        if (
            not job
            or job.state not in {"completed", "ready"}
            or e.method != "reviewed_propagation"
        ):
            raise ReviewError(
                "Completed prediction with independent engineering review required"
            )
    f = accessible_fabric(db, p.fabric_id)
    loc = None
    if p.format == "locations":
        if b.geometry or not b.location_id:
            raise ReviewError("One availability format per filing")
        loc = db.scalar(
            select(Location).where(
                Location.fabric_id == f.id, Location.location_id == b.location_id
            )
        )
        if not loc:
            raise ReviewError("Location ID absent from licensed filing Fabric version")
    else:
        if b.location_id or not b.geometry:
            raise ReviewError("One availability format per filing")
        geometry.validate_geometry(b.geometry)
        if (
            db.scalar(
                select(func.count(Availability.id)).where(
                    Availability.period_id == p.id
                )
            )
            >= 100
        ):
            raise ReviewError("Bounded polygon package limit100")
        for old in db.scalars(
            select(Availability).where(
                Availability.period_id == p.id, Availability.technology == b.technology
            )
        ):
            if specs.distinct_br(
                old.attributes["business_residential_code"],
                old.attributes["max_advertised_download_speed"],
                old.attributes["max_advertised_upload_speed"],
                b.category,
                b.down,
                b.up,
            ):
                continue
            if geometry.overlaps(old.geometry, b.geometry):
                raise ReviewError(
                    "Overlapping same-technology coverage; review maximum offered tiers and categories"
                )
    c = crypto.unseal(
        db.get(Company, p.company_id), db.get(Company, p.company_id).pii_ciphertext
    )
    attrs = dict(
        zip(
            specs.LOCATION_HEADERS,
            [
                int(c["provider_id"]),
                c["brand"],
                b.location_id,
                b.technology,
                b.down,
                b.up,
                b.low_latency,
                b.category,
            ],
        )
    )
    key = digest(
        {
            "location": b.location_id,
            "technology": b.technology,
            "category": b.category,
            "geometry": b.geometry,
        }
    )
    if db.scalar(
        select(Availability.id).where(
            Availability.period_id == p.id, Availability.claim_key == key
        )
    ):
        raise ReviewError("Duplicate availability claim")
    for old in db.scalars(
        select(Availability).where(
            Availability.period_id == p.id,
            Availability.location_id == loc.id if loc else False,
            Availability.technology == b.technology,
        )
    ):
        if not specs.distinct_br(
            old.attributes["business_residential_code"],
            old.attributes["max_advertised_download_speed"],
            old.attributes["max_advertised_upload_speed"],
            b.category,
            b.down,
            b.up,
        ):
            raise ReviewError("Conflicting business/residential availability")
    row = Availability(
        period_id=p.id,
        claim_key=key,
        location_id=loc.id if loc else None,
        technology=b.technology,
        attributes=attrs,
        geometry=b.geometry,
        evidence={
            **e.model_dump(mode="json"),
            "document_revisions": document_revisions,
        },
        approved_by=u.id,
    )
    db.add(row)
    db.flush()
    p.revision += 1
    return {"id": row.id, "revision": p.revision, "reported_to_fcc": False}


SUB_SOURCE = [
    "connection_reference",
    "service_id",
    "tract",
    "technology_code",
    "advertised_download_speed",
    "advertised_upload_speed",
    "consumer",
    "status",
    "mass_market",
    "as_of",
]


def subscriptions_preview(db, p, b):
    rows = read_csv(b.csv_text, SUB_SOURCE)
    seen = set()
    services = set()
    clean = []
    for r in rows:
        ref = r["connection_reference"]
        if not ref or len(ref) > 120 or ref in seen:
            raise ReviewError("Distinct stable source connection reference required")
        seen.add(ref)
        if (
            r["as_of"] != p.as_of.isoformat()
            or r["consumer"] not in {"0", "1"}
            or r["mass_market"] not in {"0", "1"}
            or r["status"] not in {"active", "suspended", "disconnected"}
        ):
            raise ReviewError("Source snapshot/status/consumer values invalid")
        tract = db.get(Tract, r["tract"])
        if not tract or tract.vintage != "2020":
            raise ReviewError(
                "Tract missing from operator-reviewed Census2020 registry"
            )
        technology = int(r["technology_code"])
        down = specs.speed(r["advertised_download_speed"], True)
        up = specs.speed(r["advertised_upload_speed"], True)
        if technology not in specs.TECHNOLOGIES:
            raise ReviewError("Unsupported subscription technology")
        service_id = int(r["service_id"]) if r["service_id"] else None
        if service_id:
            service = db.get(CustomerService, service_id)
            if not service or service.external_id != ref or service_id in services:
                raise ReviewError(
                    "Canonical service mismatch/duplicate; never count every service for one account"
                )
            services.add(service_id)
        scope = (p.spec_review or {}).get("subscription_scope")
        if not scope:
            raise ReviewError("Review version-aware subscription scope first")
        included = r["status"] == "active" and (
            r["mass_market"] == "1"
            if scope == "mass_market_broadband_2026"
            else max(down, up) > Decimal(".2")
        )
        clean.append(
            {
                "connection_key": crypto.digest("bdc_connection", ref),
                "service_id": service_id,
                "tract": r["tract"],
                "technology": technology,
                "down": format(down.normalize(), "f"),
                "up": format(up.normalize(), "f"),
                "consumer": r["consumer"] == "1",
                "included": included,
            }
        )
    return {
        "digest": digest(
            {
                "rows": clean,
                "as_of": p.as_of.isoformat(),
                "complete": b.snapshot_complete,
                "source": b.source_reference,
            }
        ),
        "rows": clean,
        "included": sum(x["included"] for x in clean),
        "excluded": sum(not x["included"] for x in clean),
    }


def subscriptions_import(db, u, p, b):
    v = subscriptions_preview(db, p, b)
    if b.preview_digest != v["digest"] or not b.snapshot_complete:
        raise ReviewError("Approve exact complete service snapshot preview")
    if db.scalar(select(Subscription.id).where(Subscription.period_id == p.id)):
        raise ReviewError(
            "Snapshot already imported; prepare a new filing revision, never silently replace"
        )
    for r in v["rows"]:
        db.add(
            Subscription(
                period_id=p.id,
                **r,
                source_reference=b.source_reference,
                approved_by=u.id,
            )
        )
    p.revision += 1
    return {
        "period_id": p.id,
        "revision": p.revision,
        "included": v["included"],
        "excluded": v["excluded"],
        "snapshot_complete": True,
        "source_file_sha256": hashlib.sha256(b.csv_text.encode()).hexdigest(),
        "preview_digest": v["digest"],
    }


def aggregate(rows):
    counts = defaultdict(lambda: [0, 0])
    for r in rows:
        if not r.included:
            continue
        key = (r.tract, r.technology, r.down, r.up)
        counts[key][0] += 1
        counts[key][1] += int(r.consumer)
    return [dict(zip(specs.SUB_HEADERS, [*k, *v])) for k, v in sorted(counts.items())]


def support(db, u, p, b):
    if b.technology not in specs.TECHNOLOGIES:
        raise ReviewError("Unknown technology")
    document_revisions = documents(db, b.document_ids)
    if set(b.files) - set(specs.SUPPORT_HEADERS):
        raise ReviewError("Only fixed official supporting table names allowed")
    if db.scalar(
        select(Engineering.id).where(
            Engineering.period_id == p.id, Engineering.technology == b.technology
        )
    ):
        raise ReviewError("Support already reviewed; use new filing revision")
    if b.technology == 50 and (
        b.maximum_route_feet is None or b.maximum_route_feet > 196000
    ):
        raise ReviewError("Reviewed maximum fiber route distance required")
    payload = b.model_dump(
        mode="json",
        exclude={"operation_key", "reason", "expected_revision", "document_ids"},
    )
    payload["document_revisions"] = document_revisions
    if b.technology in specs.WIRELESS and p.format == "polygons":
        validate_support_files(b.files)
    db.add(
        Engineering(
            period_id=p.id,
            technology=b.technology,
            payload=payload,
            document_ids=b.document_ids,
            approved_by=u.id,
        )
    )
    p.revision += 1
    return {"period_id": p.id, "revision": p.revision}


def validate_support_files(files):
    if set(files) != set(specs.SUPPORT_HEADERS):
        raise ReviewError("Five official wireless supporting CSV tables required")
    rows = {k: read_csv(v, specs.SUPPORT_HEADERS[k], 1000) for k, v in files.items()}
    from .engineering import validate_tables

    return validate_tables(rows)


def validation(db, p):
    errors = []
    warnings = []

    def err(code, message, record=None):
        errors.append(
            {
                "code": code,
                "message": message,
                "record": record,
                "correction": "Review the named source/record; no automatic correction",
            }
        )

    if p.spec_version != specs.SPEC["version"]:
        err(
            "REGULATORY_PROFILE_UNSUPPORTED",
            "Historical validation is retained in its immutable snapshot; current exporter requires a reviewed revision under its supported profile",
        )
    f = accessible_fabric(db, p.fabric_id)
    claims = list(
        db.scalars(
            select(Availability).where(Availability.period_id == p.id).limit(5001)
        )
    )
    subs = list(
        db.scalars(
            select(Subscription).where(Subscription.period_id == p.id).limit(5001)
        )
    )
    supporting = list(
        db.scalars(select(Engineering).where(Engineering.period_id == p.id))
    )
    if len(claims) > 5000 or len(subs) > 5000:
        raise ReviewError("Bounded filing profile exceeded")
    if p.previous_id and len((p.spec_review or {}).get("change_explanation", "")) < 20:
        err(
            "CHANGE_REVIEW",
            "Explain and review changes from the previous filing before readiness",
        )
    if (
        crypto.unseal(
            db.get(Company, p.company_id), db.get(Company, p.company_id).pii_ciphertext
        ).get("engineer_qualification")
        == "pending_review"
    ):
        err(
            "CERTIFYING_PERSONNEL",
            "Review qualified engineer and corporate officer before readiness",
        )
    if not p.spec_review:
        err(
            "REGULATORY_REVIEW",
            "Verify current period, FCC26-33/erratum, data schema and Fabric version",
        )
    if not f.complete:
        err("FABRIC_INCOMPLETE", "Finalize all authorized regional Fabric parts")
    if p.as_of > date.today():
        err(
            "FUTURE_SNAPSHOT",
            "Future reporting data cannot be frozen as current actual availability",
        )
    if not claims:
        err("AVAILABILITY_MISSING", "Reviewed availability required")
    if not db.scalar(
        select(Event.id).where(
            Event.period_id == p.id, Event.action == "subscriptions_import"
        )
    ):
        err(
            "SUBSCRIPTIONS_MISSING",
            "Complete reviewed connection snapshot required, including attested zero",
        )
    technologies = {r.technology for r in claims}
    supports = {r.technology: r for r in supporting}
    for t in technologies:
        if t not in supports:
            err(
                "ENGINEERING_MISSING",
                "Methodology/explanation/approved evidence required per technology",
                t,
            )
        else:
            try:
                verify_document_revisions(
                    db, supports[t].payload.get("document_revisions", [])
                )
                if t in specs.WIRELESS and p.format == "polygons":
                    validate_support_files(supports[t].payload["files"])
            except ValueError:
                err(
                    "ENGINEERING_INVALID",
                    "Approved documents or wireless tables incomplete",
                    t,
                )
    for r in claims:
        try:
            verify_document_revisions(db, r.evidence.get("document_revisions", []))
        except ValueError:
            err(
                "CLAIM_EVIDENCE_CHANGED",
                "Exact approved claim evidence is missing, changed or quarantined; prepare a reviewed revision",
                r.id,
            )
        if r.location_id:
            loc = db.get(Location, r.location_id)
            if not loc or loc.fabric_id != f.id:
                err("FABRIC_VERSION", "Claim does not belong to filing Fabric", r.id)
    if not f.synthetic and any(db.get(Tract, r.tract).synthetic for r in subs):
        err("SYNTHETIC_TRACT", "Synthetic Census rows cannot support a real filing")
    if f.synthetic:
        warnings.append(
            {
                "code": "SYNTHETIC_ONLY",
                "message": "Synthetic IDs/records are never eligible for official upload export",
            }
        )
    if p.deadline < date.today():
        warnings.append(
            {
                "code": "PAST_DUE",
                "message": "Deadline passed; determine revision/late filing procedure manually",
            }
        )
    warnings.append(
        {
            "code": "FCC_ACCEPTANCE_EXTERNAL",
            "message": "Internal validation does not certify, submit or establish FCC acceptance; complete portal checks and required signatures",
        }
    )
    return {
        "status": "errors" if errors else "internally_valid",
        "errors": errors,
        "warnings": warnings,
        "availability_records": len(claims),
        "subscriber_connections": sum(r.included for r in subs),
        "subscription_rows": len(aggregate(subs)),
        "official_export_eligible": not errors and not f.synthetic,
        "fcc_accepted": False,
        "spec_version": p.spec_version,
        "validator_version": specs.SPEC["version"],
    }


def freeze(db, u, p, b):
    f = accessible_fabric(db, p.fabric_id)
    report = validation(db, p)
    data = {
        "period": {
            "id": p.id,
            "as_of": str(p.as_of),
            "revision_number": p.revision_number,
            "format": p.format,
            "deadline": str(p.deadline),
            "spec_version": p.spec_version,
            "regulatory_review": p.spec_review,
        },
        "fabric": {
            "version": f.version,
            "license_reference": f.license_reference,
            "synthetic": f.synthetic,
            "source": f.source_reference,
        },
        "availability": [
            {
                "id": r.id,
                "attributes": r.attributes,
                "geometry": r.geometry,
                "evidence": r.evidence,
            }
            for r in db.scalars(
                select(Availability)
                .where(Availability.period_id == p.id)
                .order_by(Availability.id)
            )
        ],
        "subscriptions": aggregate(
            list(db.scalars(select(Subscription).where(Subscription.period_id == p.id)))
        ),
        "engineering": [
            {
                "technology": r.technology,
                "payload": r.payload,
                "document_ids": r.document_ids,
            }
            for r in db.scalars(
                select(Engineering).where(Engineering.period_id == p.id)
            )
        ],
        "source_imports": [
            {
                "action": e.action,
                "request_sha256": e.request_digest,
                "file_sha256": e.result.get("source_file_sha256"),
                "preview_digest": e.result.get(
                    "preview_digest", e.result.get("source_digest")
                ),
            }
            for e in db.scalars(
                select(Event)
                .where(
                    (
                        (Event.action == "subscriptions_import")
                        & (Event.period_id == p.id)
                    )
                    | (
                        (Event.action == "fabric_import")
                        & (Event.result["id"].as_integer() == f.id)
                    )
                )
                .order_by(Event.id)
                .limit(1000)
            )
        ],
        "validation": report,
        "specification": specs.SPEC,
    }
    snap = Snapshot(period_id=p.id, digest=digest(data), approved_by=u.id)
    crypto.initialize(snap, data)
    db.add(snap)
    db.flush()
    p.state = "frozen"
    p.revision += 1
    f.frozen = True
    return {
        "id": snap.id,
        "digest": snap.digest,
        "period_id": p.id,
        "revision": p.revision,
        "status": report["status"],
        "fcc_accepted": False,
    }


def csv_bytes(headers, rows):
    s = io.StringIO(newline="")
    w = csv.DictWriter(
        s, fieldnames=headers, extrasaction="raise", lineterminator="\r\n"
    )
    w.writeheader()
    for r in rows:
        for value in r.values():
            if isinstance(value, str):
                stripped = value.lstrip()
                if (
                    stripped.startswith(("=", "+", "@"))
                    or value.startswith(("\t", "\r"))
                    or (
                        stripped.startswith("-")
                        and not re.fullmatch(
                            r"-\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", stripped
                        )
                    )
                ):
                    raise ReviewError("Unsafe spreadsheet string; review source")
        w.writerow(r)
    return s.getvalue().encode("utf-8")


def package(db, u, id, fingerprint, official=False):
    snap = db.get(Snapshot, id)
    if not snap or fingerprint != snap.digest:
        raise ReviewError("Exact immutable snapshot approval required")
    p = period(db, snap.period_id)
    f = accessible_fabric(db, p.fabric_id)
    data = crypto.unseal(snap, snap.pii_ciphertext)
    if digest(data) != snap.digest:
        raise ReviewError("Snapshot integrity failure")
    if (
        data["specification"]["version"] != specs.SPEC["version"]
        or data["specification"]["location_headers"] != specs.LOCATION_HEADERS
    ):
        raise ReviewError(
            "Exporter does not support this immutable specification; retain original package"
        )
    live = validation(db, p)
    if not f.synthetic and not f.exports_authorized:
        raise ReviewError("Explicit licensed filing export permission required")
    if official and (
        not data["validation"]["official_export_eligible"]
        or not live["official_export_eligible"]
        or f.synthetic
    ):
        raise ReviewError(
            "Official upload files blocked; use explicitly marked internal review package"
        )
    root = "official-upload/" if official else "review-only-NOT-FOR-FCC/"
    files = {}
    if p.format == "locations":
        files[root + "availability.csv"] = csv_bytes(
            specs.LOCATION_HEADERS, [r["attributes"] for r in data["availability"]]
        )
    elif data["availability"]:
        features = []
        for r in data["availability"]:
            props = r["attributes"]
            features.append(
                {
                    "type": "Feature",
                    "geometry": r["geometry"],
                    "properties": dict(
                        zip(
                            specs.POLYGON_HEADERS,
                            [
                                props[k]
                                for k in specs.LOCATION_HEADERS
                                if k != "location_id"
                            ],
                        )
                    ),
                }
            )
        for name, content in geometry.gis_files(features).items():
            files[root + name] = content
    files[root + "subscriptions.csv"] = csv_bytes(
        specs.SUB_HEADERS, data["subscriptions"]
    )
    for item in data["engineering"]:
        payload = item["payload"]
        files[
            "engineering/technology-" + str(item["technology"]) + "-methodology.txt"
        ] = (
            payload["methodology"]
            + "\n\n"
            + payload["explanation"]
            + "\nSource: "
            + payload["source_reference"]
        ).encode()
        for name, content in payload["files"].items():
            files[root + "support-" + str(item["technology"]) + "-" + name + ".csv"] = (
                content.encode()
            )
    internal = {
        "validation": data["validation"],
        "filing-summary": data["period"],
        "source-manifest": {
            "fabric": data["fabric"],
            "specification": data["specification"],
            "documents": [
                i["payload"].get("document_revisions", []) for i in data["engineering"]
            ],
            "claim_document_revisions": [
                i["evidence"].get("document_revisions", [])
                for i in data["availability"]
            ],
            "snapshot_sha256": snap.digest,
            "source_imports": data.get("source_imports", []),
            "no_fabric_addresses_or_customer_pii": True,
        },
        "certification-checklist": {
            "manual_only": True,
            "items": [
                "Current FCC schema and deadline review",
                "Licensed Fabric release/region and Census2020 scope",
                "Reviewed serviceability and network capacity",
                "Supporting methodology/engineering files",
                "Authorized company representative review",
                "Corporate-officer and qualified-engineer certification in FCC system",
                "Manual portal upload and validation",
                "Record actual FCC receipt and validation; revise separately",
            ],
            "fcc_accepted": False,
        },
    }
    for name, value in internal.items():
        files["internal-review/" + name + ".json"] = json.dumps(
            value, indent=2, allow_nan=False
        ).encode()
    files["CHECKSUMS.sha256"] = "".join(
        hashlib.sha256(v).hexdigest() + "  " + k + "\n"
        for k, v in sorted(files.items())
    ).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content)
    audit(db, u, "export", {"snapshot_id": snap.id, "official_upload_files": official})
    return out.getvalue()


def comparison(db, a, b):
    def load(id):
        s = db.scalar(select(Snapshot).where(Snapshot.period_id == id))
        if not s:
            raise ReviewError("Both periods require immutable snapshots")
        accessible_fabric(db, period(db, id).fabric_id)
        data = crypto.unseal(s, s.pii_ciphertext)
        if digest(data) != s.digest:
            raise ReviewError("Snapshot integrity failure")
        company = db.get(Company, period(db, id).company_id)
        data["_provider_identity"] = crypto.unseal(company, company.pii_ciphertext)[
            "provider_id"
        ]
        return data

    aa, bb = load(a), load(b)
    if aa["_provider_identity"] != bb["_provider_identity"]:
        raise ReviewError("Compare filings for the same provider only")

    def values(d):
        return {
            (
                r["attributes"]["location_id"] or digest(r["geometry"]),
                r["attributes"]["technology"],
                r["attributes"]["business_residential_code"],
            ): r["attributes"]
            for r in d["availability"]
        }

    av, bv = values(aa), values(bb)
    added = set(bv) - set(av)
    removed = set(av) - set(bv)
    changed = [k for k in set(av) & set(bv) if av[k] != bv[k]]
    return {
        "added_claims": len(added),
        "removed_claims": len(removed),
        "speed_or_attribute_changes": len(changed),
        "previous_subscribers": sum(
            int(r["total_connections"]) for r in aa["subscriptions"]
        ),
        "current_subscribers": sum(
            int(r["total_connections"]) for r in bb["subscriptions"]
        ),
        "review_required": bool(added or removed or changed),
        "fabric_comparable": fabric_diff(
            db, period(db, a).fabric_id, period(db, b).fabric_id
        ),
        "technology_or_geometry_changes_appear_as_removed_added": True,
        "regulatory_profile_changed": aa["period"]["spec_version"]
        != bb["period"]["spec_version"],
        "subscription_definition_changed": aa["period"]["regulatory_review"].get(
            "subscription_scope"
        )
        != bb["period"]["regulatory_review"].get("subscription_scope"),
    }


def challenge_create(db, u, b):
    documents(db, b.document_ids)
    if b.location_id:
        l = db.get(Location, b.location_id)
        if not l:
            raise ReviewError("Unknown location")
        accessible_fabric(db, l.fabric_id)
    if b.work_order_id:
        from app.field.models import WorkOrder

        if not db.get(WorkOrder, b.work_order_id):
            raise ReviewError("Use existing technician work order")
    due = b.manual_deadline
    if due and (
        not b.rule_verified
        or not re.match(
            r"^https://([A-Za-z0-9-]+\.)*(fcc\.gov|govinfo\.gov|federalregister\.gov)/",
            b.rule_reference,
        )
    ):
        raise ReviewError(
            "Manual challenge deadline needs verified official rule/date evidence"
        )
    if b.kind == "availability" and b.confirmed_notification and b.rule_verified:
        if b.rule_reference != specs.SOURCES["challenge"]:
            raise ReviewError("Verified applicable challenge rule required")
        due = b.confirmed_notification + timedelta(days=60)
    if b.confirmed_notification and b.confirmed_notification > date.today():
        raise ReviewError("Notification event date unconfirmed/future")
    c = Challenge(
        external_reference=b.external_reference,
        kind=b.kind,
        location_id=b.location_id,
        confirmed_notification=b.confirmed_notification,
        deadline=due,
        rule_reference=b.rule_reference,
        created_by=u.id,
    )
    crypto.initialize(
        c,
        {
            "history": [
                {
                    "state": "open",
                    "notes": b.notes,
                    "actor": u.id,
                    "recorded_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
            "document_ids": b.document_ids,
            "work_order_id": b.work_order_id,
        },
    )
    db.add(c)
    db.flush()
    return {
        "id": c.id,
        "revision": c.revision,
        "deadline": str(due) if due else None,
        "automatic_submission": False,
    }


def validate_external(b):
    errors = []

    def error(n, message):
        errors.append(
            {
                "row": n,
                "message": message,
                "correction": "Correct against the pinned FCC headers and review period applicability",
            }
        )

    if b.format == "polygons":
        data = json.loads(b.content)
        if (
            data.get("type") != "FeatureCollection"
            or set(data) - {"type", "features"}
            or not isinstance(data.get("features"), list)
            or len(data["features"]) > 100
        ):
            raise ReviewError(
                "Bounded RFC7946 EPSG4326 FeatureCollection required; no guessed CRS"
            )
        rows = []
        for i, f in enumerate(data["features"], 1):
            try:
                geometry.validate_geometry(f["geometry"])
                p = f["properties"]
                if set(p) != set(specs.POLYGON_HEADERS):
                    raise ReviewError("Wrong polygon attributes")
                row = dict(
                    zip(
                        specs.LOCATION_HEADERS,
                        [
                            p["providerid"],
                            p["brandname"],
                            None,
                            p["technology"],
                            p["maxdown"],
                            p["maxup"],
                            p["lowlatency"],
                            p["bizrescode"],
                        ],
                    )
                )
                validate_attributes(row)
                for previous in rows:
                    if (
                        previous["properties"]["technology"] == p["technology"]
                        and not specs.distinct_br(
                            previous["properties"]["bizrescode"],
                            previous["properties"]["maxdown"],
                            previous["properties"]["maxup"],
                            p["bizrescode"],
                            p["maxdown"],
                            p["maxup"],
                        )
                        and geometry.overlaps(previous["geometry"], f["geometry"])
                    ):
                        raise ReviewError("Overlapping same-technology features")
                rows.append(f)
            except (ValueError, KeyError, TypeError):
                error(
                    i,
                    "Invalid geometry, fixed attributes, integer speed tiers or same-technology topology",
                )
    else:
        rows = read_csv(
            b.content,
            specs.LOCATION_HEADERS if b.format == "locations" else specs.SUB_HEADERS,
        )
        seen = set()
        offers = {}
        for i, r in enumerate(rows, 1):
            try:
                if b.format == "locations":
                    validate_attributes(r)
                    if not re.fullmatch(r"1\d{9}", r["location_id"]):
                        raise ReviewError()
                    scope = (r["location_id"], int(r["technology"]))
                    old = offers.get(scope)
                    if old and not specs.distinct_br(
                        old["business_residential_code"],
                        old["max_advertised_download_speed"],
                        old["max_advertised_upload_speed"],
                        r["business_residential_code"],
                        r["max_advertised_download_speed"],
                        r["max_advertised_upload_speed"],
                    ):
                        raise ReviewError(
                            "Conflicting combined or identical business/residential offers"
                        )
                    offers[scope] = r
                    key = (*scope, r["business_residential_code"])
                else:
                    if (
                        not re.fullmatch(r"\d{11}", r["tract"])
                        or int(r["technology_code"]) not in specs.TECHNOLOGIES
                    ):
                        raise ReviewError()
                    specs.speed(r["advertised_download_speed"], True)
                    specs.speed(r["advertised_upload_speed"], True)
                    if (
                        not 0
                        <= int(r["consumer_connections"])
                        <= int(r["total_connections"])
                        or int(r["total_connections"]) <= 0
                    ):
                        raise ReviewError()
                    key = (
                        r["tract"],
                        int(r["technology_code"]),
                        format(
                            specs.speed(
                                r["advertised_download_speed"], True
                            ).normalize(),
                            "f",
                        ),
                        format(
                            specs.speed(r["advertised_upload_speed"], True).normalize(),
                            "f",
                        ),
                    )
                if key in seen:
                    raise ReviewError()
                seen.add(key)
            except (ValueError, TypeError, KeyError):
                error(i, "Invalid or duplicate fixed availability/subscription row")
    return {
        "rows": len(rows),
        "errors": errors,
        "status": "errors" if errors else "schema_valid_only",
        "fcc_accepted": False,
        "remaining_checks": [
            "current filing applicability",
            "Fabric version/IDs and licensed scope",
            "Census2020 tract existence",
            "engineering evidence",
            "operator approval and FCC portal validation",
        ],
    }


def validate_attributes(r):
    if (
        (
            r["provider_id"] not in ("", None)
            and not re.fullmatch(r"\d{6}", str(r["provider_id"]))
        )
        or not isinstance(r["brand_name"], str)
        or not 1 <= len(r["brand_name"]) <= 120
    ):
        raise ReviewError("Invalid provider/brand")
    if (
        int(r["technology"]) not in specs.TECHNOLOGIES
        or str(r["low_latency"]) not in {"0", "1"}
        or r["business_residential_code"] not in {"B", "R", "X"}
    ):
        raise ReviewError("Invalid fixed service classification")
    specs.availability_tier(
        r["max_advertised_download_speed"], r["max_advertised_upload_speed"]
    )


def reminder(db, u, p, b):
    if b.reminder_days is None:
        raise ReviewError("Select an explicit supported reminder interval")
    old = db.scalar(
        select(Event).where(
            Event.period_id == p.id,
            Event.action == "reminder_draft",
            Event.result["reminder_days"].as_integer() == b.reminder_days,
        )
    )
    if old:
        return old.result
    due = p.deadline - timedelta(days=b.reminder_days)
    a = AuditLog(
        user_id=u.id,
        action="bdc.deadline_reminder_prepared",
        entity_type="bdc_private",
        entity_id=str(p.id),
        details={
            "period_id": p.id,
            "reminder_days": b.reminder_days,
            "due_on": str(due),
            "filing_deadline": str(p.deadline),
        },
    )
    db.add(a)
    db.flush()
    from app.notifications.slack_service import prepare

    plan = prepare(db, "audit", str(a.id), u.id)
    plan.due_at = datetime.combine(due, datetime.min.time(), tzinfo=timezone.utc)
    return {
        "plan_id": plan.id,
        "reminder_days": b.reminder_days,
        "due_on": str(due),
        "slack_approval": "separate native Slack fingerprint and provider approval required",
        "email_draft": "BDC filing review reminder. Period "
        + str(p.as_of)
        + "; deadline "
        + str(p.deadline)
        + ". Review private NOC; no customer/Fabric information.",
        "email_delivery": "BLOCKED: existing email recipient contract supports verified customers/applicants, not staff. No fake customer is created.",
        "external_delivery": False,
    }
