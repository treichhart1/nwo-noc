from decimal import InvalidOperation
from zipfile import BadZipFile
from csv import Error as CSVError
from .errors import ReviewError
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Path
from fastapi.responses import Response
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from app.api.deps import require_admin
from app.core.database import get_db
from app.signup import crypto
from . import service as s, specs
from .models import (
    Company,
    Fabric,
    Location,
    Tract,
    Period,
    Availability,
    Engineering,
    Snapshot,
    Event,
    Challenge,
)
from .contracts import (
    CompanyInput,
    FabricInput,
    PeriodInput,
    PeriodChange,
    Review,
    Candidate,
    MatchInput,
    Claim,
    SubscriberInput,
    SupportInput,
    ChallengeInput,
    ChallengeUpdate,
    TractsInput,
    ExternalStatus,
    ValidateFile,
    ExportInput,
    Change,
)

router = APIRouter(
    prefix="/api/fcc-bdc/v1",
    tags=["Private FCC BDC preparation"],
    dependencies=[Depends(require_admin)],
)


def run(db, fn, write=False):
    try:
        result = fn()
        if write:
            db.commit()
        return result
    except LookupError:
        db.rollback()
        raise HTTPException(404, "Private regulatory record not found") from None
    except PermissionError:
        db.rollback()
        raise HTTPException(
            403,
            "Licensed data access/export is unavailable; review the operator license and retention",
        ) from None
    except ReviewError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from None
    except (
        InvalidOperation,
        BadZipFile,
        CSVError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        UnicodeError,
        IntegrityError,
    ):
        db.rollback()
        raise HTTPException(
            409,
            "Review current FCC specification, exact preview, source evidence, license, record references and revision; input not committed",
        ) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503, "Private compliance storage unavailable") from None


def mutate(db, u, b, name, fn, period_id=None):
    return run(db, lambda: s.transaction(db, u, b, name, fn, period_id), True)


@router.get("/specification")
def specification():
    return specs.SPEC


@router.get("/dashboard")
def dashboard(db=Depends(get_db)):
    def read():
        return {
            "companies": [
                {"id": c.id, "profile": crypto.unseal(c, c.pii_ciphertext)}
                for c in db.scalars(
                    select(Company).order_by(Company.id.desc()).limit(20)
                )
            ],
            "periods": [
                view_period(db, p)
                for p in db.scalars(
                    select(Period)
                    .order_by(Period.as_of.desc(), Period.id.desc())
                    .limit(50)
                )
            ],
            "fabric": [
                {
                    "id": f.id,
                    "version": f.version,
                    "as_of": f.as_of,
                    "count": db.scalar(
                        select(func.count(Location.id)).where(
                            Location.fabric_id == f.id
                        )
                    ),
                    "synthetic": f.synthetic,
                    "complete": f.complete,
                    "frozen": f.frozen,
                    "retention_until": f.retention_until,
                    "access": "current"
                    if f.retention_until >= date.today()
                    else "quarantined",
                }
                for f in db.scalars(
                    select(Fabric).order_by(Fabric.id.desc()).limit(100)
                )
            ],
            "fcc_accepted": False,
            "live_portal_access": False,
        }

    return run(db, read)


def view_period(db, p):
    return {
        "id": p.id,
        "as_of": p.as_of,
        "revision_number": p.revision_number,
        "format": p.format,
        "revision": p.revision,
        "state": p.state,
        "deadline": p.deadline,
        "deadline_source": p.deadline_source,
        "fabric_id": p.fabric_id,
        "company_id": p.company_id,
        "spec_version": p.spec_version,
        "review": p.spec_review,
        "previous_id": p.previous_id,
    }


@router.post("/companies")
def companies(b: CompanyInput, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(db, u, b, "company_create", lambda: s.company(db, u, b))


@router.post("/periods")
def create_period(b: PeriodInput, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(db, u, b, "period_create", lambda: s.create_period(db, u, b))


@router.get("/periods/{id}")
def get_period(id: int = Path(gt=0), db=Depends(get_db)):
    def read():
        p = s.period(db, id)
        s.accessible_fabric(db, p.fabric_id)
        snap = db.scalar(select(Snapshot).where(Snapshot.period_id == id))
        return {
            **view_period(db, p),
            "validation": s.validation(db, p),
            "claims": [
                {
                    "id": r.id,
                    "attributes": r.attributes,
                    "geometry": r.geometry,
                    "evidence": r.evidence,
                }
                for r in db.scalars(
                    select(Availability)
                    .where(Availability.period_id == id)
                    .order_by(Availability.id)
                    .limit(300)
                )
            ],
            "engineering": [
                {
                    "technology": e.technology,
                    "payload": e.payload,
                    "document_ids": e.document_ids,
                }
                for e in db.scalars(
                    select(Engineering).where(Engineering.period_id == id)
                )
            ],
            "snapshot": {"id": snap.id, "digest": snap.digest} if snap else None,
            "history": [
                {
                    "id": e.id,
                    "action": e.action,
                    "result": e.result,
                    "created_at": e.created_at,
                }
                for e in db.scalars(
                    select(Event)
                    .where(Event.period_id == id)
                    .order_by(Event.id.desc())
                    .limit(100)
                )
            ],
        }

    return run(db, read)


@router.post("/periods/{id}/review")
def review(id: int, b: Review, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(
        db,
        u,
        b,
        "period_review",
        lambda: s.review_period(db, s.period(db, id, b, True), b),
        id,
    )


@router.post("/fabric/preview")
def preview(b: FabricInput, db=Depends(get_db)):
    def read():
        v = s.fabric_preview(b)
        v.pop("rows")
        return v

    return run(db, read)


@router.post("/fabric/import")
def fabric_import(b: FabricInput, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(db, u, b, "fabric_import", lambda: s.fabric_import(db, u, b))


@router.post("/fabric/{id}/complete")
def finalize_fabric(id: int, b: Change, db=Depends(get_db), u=Depends(require_admin)):
    def work():
        f = s.accessible_fabric(db, id)
        if f.frozen or not db.scalar(
            select(Location.id).where(Location.fabric_id == id)
        ):
            raise ValueError("Missing regional version or already frozen")
        f.complete = True
        return {"id": id, "complete": True}

    return mutate(db, u, b, "fabric_finalize", work)


@router.get("/fabric/compare")
def diff(a: int = Query(gt=0), b: int = Query(gt=0), db=Depends(get_db)):
    return run(db, lambda: s.fabric_diff(db, a, b))


@router.get("/fabric/{id}/locations")
def locations(
    id: int,
    west: float = Query(-88.5, ge=-180, le=180),
    east: float = Query(-80, ge=-180, le=180),
    south: float = Query(37.5, ge=-90, le=90),
    north: float = Query(42.5, ge=-90, le=90),
    offset: int = Query(0, ge=0, le=1000000),
    db=Depends(get_db),
):
    def read():
        s.accessible_fabric(db, id)
        if not (
            west < east and south < north and east - west <= 15 and north - south <= 15
        ):
            raise ValueError("Regional bounds required")
        rows = db.scalars(
            select(Location)
            .where(
                Location.fabric_id == id,
                Location.latitude.between(south, north),
                Location.longitude.between(west, east),
            )
            .order_by(Location.id)
            .offset(offset)
            .limit(301)
        ).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "location_id": r.location_id,
                    "latitude": r.latitude,
                    "longitude": r.longitude,
                    "address": crypto.unseal(r, r.pii_ciphertext),
                }
                for r in rows[:300]
            ],
            "next_offset": offset + 300 if len(rows) > 300 else None,
            "private_licensed": True,
        }

    return run(db, read)


@router.post("/matching/preview")
def match_preview(b: Candidate, db=Depends(get_db)):
    return run(db, lambda: s.candidates(db, b))


@router.post("/matching/approve")
def match_approve(b: MatchInput, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(db, u, b, "match_approve", lambda: s.approve_match(db, u, b))


@router.post("/periods/{id}/availability")
def availability(id: int, b: Claim, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(
        db,
        u,
        b,
        "availability_approve",
        lambda: s.claim(db, u, s.period(db, id, b, True), b),
        id,
    )


@router.post("/periods/{id}/subscriptions/preview")
def subscriber_preview(id: int, b: SubscriberInput, db=Depends(get_db)):
    def read():
        v = s.subscriptions_preview(db, s.period(db, id), b)
        v.pop("rows")
        return v

    return run(db, read)


@router.post("/periods/{id}/subscriptions/import")
def subscriber_import(
    id: int, b: SubscriberInput, db=Depends(get_db), u=Depends(require_admin)
):
    return mutate(
        db,
        u,
        b,
        "subscriptions_import",
        lambda: s.subscriptions_import(db, u, s.period(db, id, b, True), b),
        id,
    )


@router.post("/tracts")
def tracts(b: TractsInput, db=Depends(get_db), u=Depends(require_admin)):
    def work():
        if b.synthetic:
            s.synthetic_only()
        rows = s.read_csv(b.csv_text, ["tract"], 10000)
        for r in rows:
            if not __import__("re").fullmatch(r"\d{11}", r["tract"]) or r["tract"][
                :2
            ] not in {
                "01",
                "02",
                "04",
                "05",
                "06",
                "08",
                "09",
                "10",
                "11",
                "12",
                "13",
                "15",
                "16",
                "17",
                "18",
                "19",
                "20",
                "21",
                "22",
                "23",
                "24",
                "25",
                "26",
                "27",
                "28",
                "29",
                "30",
                "31",
                "32",
                "33",
                "34",
                "35",
                "36",
                "37",
                "38",
                "39",
                "40",
                "41",
                "42",
                "44",
                "45",
                "46",
                "47",
                "48",
                "49",
                "50",
                "51",
                "53",
                "54",
                "55",
                "56",
                "60",
                "66",
                "69",
                "72",
                "78",
            }:
                raise ValueError("Invalid Census tract")
            old = db.get(Tract, r["tract"])
            if old and (
                old.synthetic != b.synthetic
                or old.source_reference != b.source_reference
            ):
                raise ValueError("Existing Census source differs; no silent override")
            if not old:
                db.add(
                    Tract(
                        code=r["tract"],
                        vintage="2020",
                        source_reference=b.source_reference,
                        synthetic=b.synthetic,
                    )
                )
        return {
            "count": len(rows),
            "vintage": "2020",
            "source_verified_by_operator": True,
        }

    return mutate(db, u, b, "tract_registry_import", work)


@router.post("/periods/{id}/engineering")
def engineering(id: int, b: SupportInput, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(
        db,
        u,
        b,
        "engineering_review",
        lambda: s.support(db, u, s.period(db, id, b, True), b),
        id,
    )


@router.post("/validate-file")
def validate_file(b: ValidateFile, db=Depends(get_db)):
    return run(db, lambda: s.validate_external(b))


@router.post("/periods/{id}/freeze")
def freeze(id: int, b: PeriodChange, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(
        db,
        u,
        b,
        "snapshot_freeze",
        lambda: s.freeze(db, u, s.period(db, id, b, True), b),
        id,
    )


@router.post("/exports")
def export(b: ExportInput, db=Depends(get_db), u=Depends(require_admin)):
    def work():
        if not b.privacy_reviewed:
            raise ValueError(
                "Explicit privacy/licensing and exact snapshot approval required"
            )
        data = s.package(db, u, b.snapshot_id, b.fingerprint, b.official)
        previous = db.scalar(
            select(Event).where(Event.operation_key == str(b.operation_key))
        )
        request = s.digest(b.model_dump(mode="json"))
        if previous and previous.request_digest != request:
            raise ReviewError("Export operation reused with changed approval")
        if not previous:
            db.add(
                Event(
                    period_id=db.get(Snapshot, b.snapshot_id).period_id,
                    operation_key=str(b.operation_key),
                    request_digest=request,
                    action="export",
                    result={
                        "snapshot_id": b.snapshot_id,
                        "official_upload_files": b.official,
                        "sha256": __import__("hashlib").sha256(data).hexdigest(),
                    },
                    actor_id=u.id,
                )
            )
        db.commit()
        return Response(
            data,
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="nwo-bdc-review.zip"',
                "Cache-Control": "no-store",
            },
        )

    return run(db, work)


@router.get("/compare")
def compare(a: int = Query(gt=0), b: int = Query(gt=0), db=Depends(get_db)):
    return run(db, lambda: s.comparison(db, a, b))


@router.post("/periods/{id}/events")
def record_event(
    id: int, b: ExternalStatus, db=Depends(get_db), u=Depends(require_admin)
):
    def work():
        p = s.period(db, id)
        if b.action == "reminder_draft":
            return s.reminder(db, u, p, b)
        if p.state != "frozen":
            raise ValueError("Record confirmations against immutable filing only")
        return {
            "period_id": id,
            "action": b.action,
            "operator_supplied_reference": b.reference,
            "verified_by_fcc_api": False,
            "automatic_submission": False,
        }

    return mutate(db, u, b, b.action, work, id)


@router.get("/challenges")
def challenges(offset: int = Query(0, ge=0), db=Depends(get_db)):
    def read():
        rows = list(
            db.scalars(
                select(Challenge)
                .order_by(Challenge.id.desc())
                .offset(offset)
                .limit(100)
            )
        )
        for c in rows:
            if c.location_id:
                s.accessible_fabric(db, db.get(Location, c.location_id).fabric_id)
        return [
            {
                "id": c.id,
                "reference": c.external_reference,
                "kind": c.kind,
                "notification": c.confirmed_notification,
                "deadline": c.deadline,
                "state": c.state,
                "revision": c.revision,
                "details": crypto.unseal(c, c.pii_ciphertext),
            }
            for c in rows
        ]

    return run(db, read)


@router.post("/challenges")
def challenge_create(b: ChallengeInput, db=Depends(get_db), u=Depends(require_admin)):
    return mutate(db, u, b, "challenge_create", lambda: s.challenge_create(db, u, b))


@router.post("/challenges/{id}")
def challenge_update(
    id: int, b: ChallengeUpdate, db=Depends(get_db), u=Depends(require_admin)
):
    def work():
        c = db.scalar(select(Challenge).where(Challenge.id == id).with_for_update())
        if not c or c.revision != b.expected_revision:
            raise ValueError("Challenge missing/changed")
        v = crypto.unseal(c, c.pii_ciphertext)
        v["history"].append(
            {
                "state": b.state,
                "notes": b.notes,
                "actor": u.id,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        c.pii_ciphertext = crypto.seal(c, v)
        c.state = b.state
        c.revision += 1
        return {
            "id": c.id,
            "revision": c.revision,
            "state": c.state,
            "submitted": False,
        }

    return mutate(db, u, b, "challenge_update", work)
