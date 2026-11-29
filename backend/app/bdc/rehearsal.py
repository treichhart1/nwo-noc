"""Offline staging GUI rehearsal only; never real Fabric or reportable coverage."""

import json
from datetime import date
from uuid import uuid4
from sqlalchemy import select, func
from app.core.database import SessionLocal
from app.models.entities import User, Device, Site, Sector, NetworkLink
from app.maintenance_ops.models import Document, Version
from app.maintenance_ops.service import trusted_clean
from app.planning.models import Job
from app.unified.models import Edge
from . import service as s, specs
from .contracts import (
    CompanyInput,
    FabricInput,
    PeriodInput,
    Review,
    Claim,
    Evidence,
    SupportInput,
    SubscriberInput,
    PeriodChange,
    ChallengeInput,
)
from .models import Fabric, Period, Tract, Event


def supporting():
    rows = {k: dict.fromkeys(v, "0") for k, v in specs.SUPPORT_HEADERS.items()}
    rows["models"].update(
        model_id="synthetic-model",
        tool_name="Synthetic fixture only — not a propagation certification",
        tool_version="1",
        tool_developer="Synthetic",
        model_resolution="30",
        receiver_height="6",
        terrain_source="Synthetic",
        terrain_vintage="2026",
        terrain_resolution="30",
        clutter_source="Synthetic",
        clutter_vintage="2026",
        clutter_resolution="30",
        calibration_flag="1",
        calibration_date="2026-06-01",
        calibration_process="Synthetic fixture, no real measurements",
    )
    rows["sites"].update(
        site_id="synthetic-site",
        latitude="41.100000",
        longitude="-84.200000",
        site_height="280",
        model_id="synthetic-model",
        morphology="1",
    )
    rows["carriers"].update(
        site_id="synthetic-site",
        antenna_model="Synthetic",
        technology="105",
        downlink_link_budget_id="down",
        uplink_link_budget_id="up",
        downlink_carrier_aggregation_frequencies="5800",
        uplink_carrier_aggregation_frequencies="5800",
    )
    rows["budgets"].update(
        technology="105",
        duplex_scheme="D",
        allocation_ratio="50:50",
        morphology="1",
        target_speed="100",
        modulation_scheme="16-QAM 2/3",
        antenna_configuration="2x2",
        operational_frequency="5800",
        channel_bandwidth="20",
        total_subcarriers="100",
        subcarrier_spacing="15",
        cell_load="0.5",
        required_subcarriers="50",
        required_sinr="10",
        total_eirp="36",
        cell_edge_probability="0.75",
    )
    rows["budgets"].update(
        spectral_efficiency="1.70",
        total_tx_power="30.00",
        tx_antenna_gain="8.00",
        total_tx_losses="2.00",
        rx_sensitivity="-90.00",
        thermal_noise_power="-173.98",
        thermal_noise_power_per_subcarrier="-132.21",
        total_noise_power_per_subcarrier="-130.21",
        fading_std_deviation="8.00",
        fade_margin="10.00",
        mapl="136.00",
        minimum_signal_strength="-106.00",
    )
    rows["clutter"].update(
        category_number="1",
        category_description="Synthetic",
        constant_signal_loss="1",
        variable_signal_loss="1",
        model_id="synthetic-model",
    )
    out = {
        k: s.csv_bytes(specs.SUPPORT_HEADERS[k], [v]).decode()
        for k, v in rows.items()
        if k != "budgets"
    }
    out["budgets"] = s.csv_bytes(
        specs.SUPPORT_HEADERS["budgets"],
        [
            {**rows["budgets"], "link_budget_id": id, "link_direction": direction}
            for id, direction in [("down", "D"), ("up", "U")]
        ],
    ).decode()
    return out


def run():
    s.synthetic_only()
    with SessionLocal() as db:
        if (
            set(db.scalars(select(Device.source))) != {"synthetic"}
            or db.scalar(select(func.count(Device.id))) < 400
        ):
            raise RuntimeError("Existing isolated WISP fixture required")
        if db.scalar(select(Fabric.id).where(Fabric.version == "gui-synthetic-2026")):
            raise RuntimeError("Preserve existing rehearsal; do not reseed")
        u = db.scalar(select(User).where(User.username == "acceptance"))
        if not u or u.role != "admin":
            raise RuntimeError("Existing synthetic administrator required")

        def args():
            return dict(
                operation_key=uuid4(),
                reason="Synthetic GUI rehearsal; no FCC filing or real records",
            )

        co = s.company(
            db,
            u,
            CompanyInput(
                **args(),
                name="Northwest Ohio Broadband — synthetic review",
                brand="NWO Broadband synthetic",
                frn="0000000000",
                provider_id="131425",
                contact_name="Synthetic filing contact",
                contact_email="filing@example.com",
                officer="Synthetic authorized officer",
                engineer="Synthetic engineering reviewer",
                engineer_qualification="degree_and_seven_years",
            ),
        )
        sector = db.scalar(
            select(Sector).where(Sector.status == "active").order_by(Sector.id)
        )
        fiber = db.scalar(
            select(Edge)
            .where(
                Edge.technology == "fiber",
                Edge.layer == "physical",
                Edge.state == "installed",
            )
            .order_by(Edge.id)
        )
        docs = []
        for d in db.scalars(
            select(Document).where(
                Document.deleted_at.is_(None), Document.approved_revision.is_not(None)
            )
        ):
            v = db.scalar(
                select(Version).where(
                    Version.document_id == d.id, Version.number == d.approved_revision
                )
            )
            if v and trusted_clean(v):
                docs = [d.id]
                break
        if not sector or not fiber or not docs:
            raise RuntimeError(
                "Existing synthetic sector, operational fiber and approved scanned document required"
            )
        job = Job(
            kind="coverage",
            state="completed",
            progress=100,
            result={"synthetic_only": True, "not_fcc_certified": True},
            created_by=u.id,
        )
        db.add(job)
        if not db.get(Tract, "39039000100"):
            db.add(
                Tract(
                    code="39039000100",
                    vintage="2020",
                    source_reference="Fictional Census fixture; no certification",
                    synthetic=True,
                )
            )
        db.flush()
        ids = []
        for year, fmt, previous in [
            (2025, "locations", None),
            (2026, "locations", 0),
            (2026, "polygons", None),
        ]:
            version = "gui-synthetic-" + str(year)
            f = db.scalar(select(Fabric).where(Fabric.version == version))
            if not f:
                csv = "location_id,address,unit,latitude,longitude,county,bsl_flag\n1000000121,Fictional Test Lane,A,41.1,-84.2,39039,1\n"
                b = FabricInput(
                    **args(),
                    version=version,
                    as_of=date(year, 6, 30),
                    license_reference="Synthetic only; published example ID not a real Fabric assignment",
                    source_reference="Fictional GUI fixture, no CostQuest records",
                    retention_until=date(2099, 1, 1),
                    counties=["39039"],
                    synthetic=True,
                    authorized=True,
                    content=csv,
                    columns={
                        k: k
                        for k in [
                            "location_id",
                            "address",
                            "unit",
                            "latitude",
                            "longitude",
                            "county",
                            "bsl_flag",
                        ]
                    },
                )
                b.preview_digest = s.fabric_preview(b)["digest"]
                fid = s.fabric_import(db, u, b)["id"]
                f = db.get(Fabric, fid)
                f.complete = True
            out = s.create_period(
                db,
                u,
                PeriodInput(
                    **args(),
                    as_of=date(year, 6, 30),
                    format=fmt,
                    company_id=co["id"],
                    fabric_id=f.id,
                    previous_id=ids[0] if previous == 0 else None,
                ),
            )
            p = db.get(Period, out["id"])
            s.review_period(
                db,
                p,
                Review(
                    **args(),
                    expected_revision=p.revision,
                    current_sources_reviewed=True,
                    fabric_period_verified=True,
                    reference="Synthetic review of versioned official sources; no real certification",
                    subscription_scope="mass_market_broadband_2026"
                    if year == 2026
                    else "legacy_200kbps",
                    change_explanation="Synthetic speed change reviewed for GUI comparison; no actual network availability claim",
                ),
            )
            for t in [70, 50] if fmt == "polygons" else [70]:
                e = dict(
                    method="constructed_fiber"
                    if t == 50
                    else "reviewed_propagation"
                    if fmt == "polygons"
                    else "field_verified",
                    document_ids=docs,
                    source_reference="Synthetic operational fixture only; not filing evidence",
                    observed_on=date(year, 6, 1),
                    operational_as_of=date(year, 6, 1),
                    facilities_based=True,
                    arrangement="facilities_based_fixed",
                    standard_installation=True,
                    installation_business_days=7,
                    network_extension_required=False,
                    capacity_mbps=1000,
                )
                if t == 50:
                    e.update(fiber_edge_id=fiber.id, route_feet=1000, drop_feet=100)
                else:
                    e.update(
                        site_id=sector.site_id,
                        sector_id=sector.id,
                        planning_job_id=job.id if fmt == "polygons" else None,
                    )
                g = {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [-84.22, 41.08],
                            [-84.18, 41.08],
                            [-84.18, 41.12],
                            [-84.22, 41.12],
                            [-84.22, 41.08],
                        ]
                    ],
                }
                s.claim(
                    db,
                    u,
                    p,
                    Claim(
                        **args(),
                        expected_revision=p.revision,
                        location_id="1000000121" if fmt == "locations" else None,
                        technology=t,
                        down=100 if year == 2026 else 25,
                        up=20 if year == 2026 else 3,
                        low_latency=1,
                        category="R",
                        geometry=g if fmt == "polygons" else None,
                        evidence=Evidence(**e),
                    ),
                )
                s.support(
                    db,
                    u,
                    p,
                    SupportInput(
                        **args(),
                        expected_revision=p.revision,
                        technology=t,
                        methodology="Synthetic methodology for GUI testing only; not reportable engineering evidence.",
                        explanation="Fictional fixtures demonstrate review controls. No real propagation or fiber serviceability is certified.",
                        source_reference="Synthetic private document and canonical infrastructure references",
                        maximum_route_feet=1000 if t == 50 else None,
                        files=supporting() if t == 70 and fmt == "polygons" else {},
                        document_ids=docs,
                    ),
                )
            content = (
                ",".join(s.SUB_SOURCE)
                + "\n"
                + f"synthetic-connection-{year},,39039000100,70,100,20,1,active,1,{year}-06-30\n"
            )
            b = SubscriberInput(
                **args(),
                expected_revision=p.revision,
                csv_text=content,
                source_reference="Fictional reviewed subscription snapshot",
                snapshot_complete=True,
            )
            b.preview_digest = s.subscriptions_preview(db, p, b)["digest"]
            s.transaction(
                db,
                u,
                b,
                "subscriptions_import",
                lambda: s.subscriptions_import(db, u, p, b),
                p.id,
            )
            db.flush()
            s.freeze(db, u, p, PeriodChange(**args(), expected_revision=p.revision))
            db.flush()
            ids.append(p.id)
        s.challenge_create(
            db,
            u,
            ChallengeInput(
                **args(),
                external_reference="SYNTHETIC-GUI-CHALLENGE",
                kind="availability",
                confirmed_notification=date(2026, 10, 1),
                rule_verified=True,
                rule_reference=specs.SOURCES["challenge"],
                notes="Fictional challenge for private workflow review; no real FCC challenge or customer",
                document_ids=docs,
            ),
        )
        db.commit()
        print(
            json.dumps(
                {
                    "period_id": ids[1],
                    "previous_id": ids[0],
                    "map_period_id": ids[2],
                    "synthetic_only": True,
                    "fcc_filings": 0,
                    "real_fabric_records": 0,
                }
            )
        )


if __name__ == "__main__":
    run()
