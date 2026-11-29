"""Synthetic regulatory contract tests; no real Fabric or FCC submission."""

import base64
import io
import json
import sqlite3
import struct
import zipfile
from datetime import date
from types import SimpleNamespace
from uuid import uuid4
import pytest
from pydantic import ValidationError
from app.bdc import specs, geometry, service
from app.bdc.contracts import FabricInput, ValidateFile, CompanyInput


def fabric(**kwargs):
    values = dict(
        operation_key=uuid4(),
        reason="Synthetic license review only",
        version="synthetic-2026",
        as_of=date(2026, 6, 30),
        license_reference="synthetic-only-not-real-Fabric",
        source_reference="published FCC example ID; fictional record",
        retention_until=date(2099, 1, 1),
        counties=["39039"],
        authorized=True,
        content="location_id,address,unit,latitude,longitude,county,bsl_flag\n1000000121,Example Test Lane,A,41.1,-84.2,39039,1\n",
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
    values.update(kwargs)
    return FabricInput(**values)


def polygon(x=0, y=0):
    return {
        "type": "Polygon",
        "coordinates": [[[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1], [x, y]]],
    }


def feature(g=None):
    return {
        "type": "Feature",
        "geometry": g or polygon(),
        "properties": dict(
            zip(specs.POLYGON_HEADERS, [131425, "Synthetic", 70, 100, 20, 1, "R"])
        ),
    }


@pytest.mark.parametrize(
    "asof,expected",
    [(date(2026, 6, 30), date(2026, 9, 1)), (date(2026, 12, 31), date(2027, 3, 1))],
)
def test_calendar_does_not_guess_holiday_adjustments(asof, expected):
    assert specs.deadline(asof) == expected


def test_arbitrary_snapshot_rejected():
    with pytest.raises(ValueError):
        specs.deadline(date(2026, 7, 1))


@pytest.mark.parametrize("down,up", [(0, 0), (10, 1), (25, 3), (1000, 1000)])
def test_fcc_availability_tiers(down, up):
    assert specs.availability_tier(down, up) == (down, up)


@pytest.mark.parametrize(
    "down,up", [(5, 1), (10, 2), (25, 2), (24, 3), (100.1, 20), ("NaN", 20), (-1, 3)]
)
def test_non_fcc_tiers_not_silently_rounded(down, up):
    with pytest.raises(ValueError):
        specs.availability_tier(down, up)


@pytest.mark.parametrize("value", ["10.001", "11.5", "NaN", "Infinity", "0.0001"])
def test_subscription_precision_rejected(value):
    with pytest.raises(ValueError):
        specs.speed(value, True)


def test_distinct_official_headers_and_versioned_sources():
    assert len(specs.LOCATION_HEADERS) == 8 and len(specs.POLYGON_HEADERS) == 7
    assert (
        specs.POLYGON_HEADERS[0] == "providerid"
        and specs.LOCATION_HEADERS[0] == "provider_id"
    )
    assert specs.SUB_HEADERS[-2:] == ["total_connections", "consumer_connections"]
    assert specs.SUPPORT_HEADERS["models"][1:4] == [
        "tool_name",
        "tool_version",
        "tool_developer",
    ]
    assert "2026_order" in specs.SOURCES and "2026_erratum" in specs.SOURCES
    assert "PE-only" in specs.SPEC["certification"]


def test_fabric_preview_is_exact_source_and_policy_bound():
    b = fabric()
    a = service.fabric_preview(b)
    assert a["count"] == 1 and a["rows"][0]["location_id"] == "1000000121"
    assert (
        service.fabric_preview(b.model_copy(update={"content": b.content + "\n"}))[
            "digest"
        ]
        != a["digest"]
    )
    assert (
        service.fabric_preview(b.model_copy(update={"exports_authorized": True}))[
            "digest"
        ]
        != a["digest"]
    )


def test_fabric_duplicates_regional_filter_and_bsl():
    b = fabric()
    row = b.content.splitlines()[1]
    result = service.fabric_preview(
        b.model_copy(
            update={
                "content": b.content
                + row
                + "\n"
                + row.replace("39039", "18033")
                + "\n"
                + row[:-1]
                + "0\n"
            }
        )
    )
    assert (
        result["count"],
        result["duplicates"],
        result["outside_region"],
        result["non_serviceable"],
    ) == (1, 1, 1, 1)


@pytest.mark.parametrize(
    "old,new",
    [
        ("1000000121", "invalid"),
        ("41.1", "NaN"),
        ("39039", "xx039"),
        ("Example Test Lane", "\x00"),
    ],
)
def test_invalid_fabric_records_rejected(old, new):
    b = fabric()
    with pytest.raises(ValueError):
        service.fabric_preview(
            b.model_copy(update={"content": b.content.replace(old, new)})
        )


def test_conflicting_duplicate_rejected():
    b = fabric()
    with pytest.raises(ValueError):
        service.fabric_preview(
            b.model_copy(
                update={
                    "content": b.content
                    + b.content.splitlines()[1].replace("41.1", "41.2")
                    + "\n"
                }
            )
        )


@pytest.mark.parametrize(
    "name", ["../locations.csv", "nested/locations.csv", ".hidden.csv", "locations.sql"]
)
def test_zip_traversal_and_non_csv_rejected(name):
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as archive:
        archive.writestr(name, fabric().content)
    with pytest.raises(ValueError):
        service.fabric_preview(
            fabric(
                content=base64.b64encode(z.getvalue()).decode(), encoding="zip_base64"
            )
        )


def test_authorized_flat_zip_import_preview():
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as archive:
        archive.writestr("locations.csv", fabric().content)
    assert (
        service.fabric_preview(
            fabric(
                content=base64.b64encode(z.getvalue()).decode(), encoding="zip_base64"
            )
        )["count"]
        == 1
    )


def test_license_and_mapping_fail_closed():
    with pytest.raises(ValueError):
        service.fabric_preview(fabric(authorized=False))
    with pytest.raises(ValueError):
        service.fabric_preview(fabric(retention_until=date(2020, 1, 1)))
    with pytest.raises(ValueError):
        service.fabric_preview(fabric(columns={"location_id": "guessed"}))


def test_polygon_holes_and_boundary_touch():
    a = polygon()
    geometry.validate_geometry(a)
    assert geometry.overlaps(a, polygon(0.5, 0.5)) and geometry.overlaps(a, a)
    assert not geometry.overlaps(a, polygon(1, 0))
    hole = polygon()
    hole["coordinates"].append(
        [[0.2, 0.2], [0.2, 0.8], [0.8, 0.8], [0.8, 0.2], [0.2, 0.2]]
    )
    geometry.validate_geometry(hole)
    tiny = {
        "type": "Polygon",
        "coordinates": [[[0.3, 0.3], [0.4, 0.3], [0.4, 0.4], [0.3, 0.4], [0.3, 0.3]]],
    }
    assert not geometry.overlaps(hole, tiny)


@pytest.mark.parametrize(
    "g",
    [
        {"type": "MultiPolygon", "coordinates": []},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [0, 1], [1, 0], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]]},
        {
            "type": "Polygon",
            "coordinates": [[[0, 0], [float("nan"), 0], [1, 1], [0, 0]]],
        },
    ],
)
def test_invalid_geometries_rejected(g):
    with pytest.raises(ValueError):
        geometry.validate_geometry(g)


def test_gis_writers_preserve_geometry_attributes_and_crs(tmp_path):
    files = geometry.gis_files([feature()])
    assert len(files) == 7
    gj = json.loads(files["availability.geojson"])
    assert gj["features"][0] == feature()
    target = tmp_path / "out.gpkg"
    target.write_bytes(files["availability.gpkg"])
    with sqlite3.connect(target) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA application_id").fetchone()[0] == 1196444487
        assert (
            db.execute("SELECT srs_id FROM gpkg_geometry_columns").fetchone()[0] == 4326
        )
        blob, brand = db.execute("SELECT geom,brandname FROM availability").fetchone()
        assert blob[:4] == b"GP\0\1" and brand == "Synthetic"
        assert struct.unpack("<i", blob[4:8])[0] == 4326
        assert blob[8:] == geometry.wkb(polygon())
    shp = files["availability.shp"]
    assert struct.unpack(">i", shp[:4])[0] == 9994
    assert struct.unpack(">i", shp[24:28])[0] * 2 == len(shp)
    assert struct.unpack("<i", shp[108:112])[0] == 5
    dbf = files["availability.dbf"]
    assert struct.unpack("<I", dbf[4:8])[0] == 1
    assert b"providerid" in dbf and b"brandname" in dbf


def test_subscription_aggregation_counts_connections_not_accounts():
    a = dict(tract="39039000100", technology=70, down="100", up="20", included=True)
    result = service.aggregate(
        [
            SimpleNamespace(**a, consumer=True),
            SimpleNamespace(**a, consumer=False),
            SimpleNamespace(**{**a, "included": False}, consumer=True),
        ]
    )
    assert (
        result[0]["total_connections"] == 2 and result[0]["consumer_connections"] == 1
    )


def test_external_validator_keeps_unknown_acceptance_and_rejects_private_or_wrong_headers():
    content = (
        ",".join(specs.LOCATION_HEADERS)
        + "\n131425,Synthetic,1000000121,70,100,20,1,R\n"
    )
    b = ValidateFile(format="locations", content=content)
    result = service.validate_external(b)
    assert result["status"] == "schema_valid_only" and result["fcc_accepted"] is False
    assert service.validate_external(
        b.model_copy(update={"content": content + content.splitlines()[1] + "\n"})
    )["errors"]
    with pytest.raises(ValueError):
        service.validate_external(
            b.model_copy(
                update={"content": content.replace("provider_id", "providerid")}
            )
        )


def test_geojson_unknown_crs_rejected():
    data = {
        "type": "FeatureCollection",
        "features": [feature()],
        "crs": {"name": "unknown"},
    }
    with pytest.raises(ValueError):
        service.validate_external(
            ValidateFile(format="polygons", content=json.dumps(data))
        )


def test_no_fcc_password_or_mfa_fields():
    assert not {"password", "mfa", "portal_token"} & CompanyInput.model_fields.keys()
    with pytest.raises(ValidationError):
        fabric(portal_password="not-stored")


def test_private_router_and_public_gateway_isolation():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.customer_status.public_app import app as status_app
    from app.signup.public_app import app as signup_app

    with TestClient(app) as c:
        r = c.get("/api/fcc-bdc/v1/specification")
        assert r.status_code in {401, 403}
    for public in [status_app, signup_app]:
        assert not any("fcc-bdc" in getattr(r, "path", "") for r in public.routes)


@pytest.mark.parametrize("value", ["=1+1", "  @SUM(A1)", "-cmd", "\t1+1"])
def test_export_spreadsheet_formula_rejected(value):
    with pytest.raises(ValueError):
        service.csv_bytes(["brand"], [{"brand": value}])


def test_export_preserves_negative_numeric_engineering_coordinates():
    assert b"-84.2" in service.csv_bytes(["longitude"], [{"longitude": "-84.2"}])


def test_wireless_support_optional_calibration_fields_and_directional_budgets():
    from app.bdc.rehearsal import supporting

    data = supporting()
    assert service.validate_support_files(data)
    rows = service.read_csv(data["models"], specs.SUPPORT_HEADERS["models"])
    rows[0]["calibration_date"] = ""
    rows[0]["calibration_process"] = ""
    data["models"] = service.csv_bytes(specs.SUPPORT_HEADERS["models"], rows).decode()
    assert service.validate_support_files(data)
    data = supporting()
    data["carriers"] = data["carriers"].replace(",down,up,", ",up,down,")
    with pytest.raises(ValueError):
        service.validate_support_files(data)


@pytest.mark.parametrize(
    "table,key,value",
    [
        ("carriers", "technology", "70"),
        ("budgets", "technology", "71"),
        ("budgets", "duplex_scheme", "TDD"),
        ("budgets", "modulation_scheme", "16-QAM"),
        ("budgets", "antenna_configuration", "2/2"),
        ("budgets", "allocation_ratio", "0:1"),
        ("budgets", "total_tx_power", "0"),
        ("budgets", "rx_sensitivity", "0"),
        ("budgets", "cell_load", "0.49"),
        ("budgets", "required_subcarriers", "0"),
        ("budgets", "total_subcarriers", "2.5"),
        ("budgets", "channel_bandwidth", "1001"),
        ("budgets", "cell_edge_probability", "0.74"),
        ("budgets", "eirp_per_subcarrier", "36"),
        ("budgets", "mapl", "0"),
        ("budgets", "total_tx_losses", "11"),
        ("budgets", "thermal_noise_power", "1"),
        ("budgets", "minimum_signal_strength", "0"),
        ("sites", "site_height", "not-numeric"),
        ("sites", "site_height", "6501"),
        ("sites", "morphology", "4"),
        ("sites", "latitude", "41.1"),
        ("models", "model_resolution", "1.5"),
        ("models", "terrain_vintage", "2026-02-30"),
        ("models", "receiver_height", "5.55"),
        ("models", "calibration_date", "2026"),
        ("models", "calibration_flag", "0"),
        ("clutter", "constant_signal_loss", "-1"),
        ("clutter", "variable_signal_loss", "0.01"),
        ("clutter", "category_number", "-1"),
    ],
)
def test_official_wireless_field_types_ranges_and_code_domains(table, key, value):
    from app.bdc.rehearsal import supporting

    data = supporting()
    rows = service.read_csv(data[table], specs.SUPPORT_HEADERS[table])
    rows[0][key] = value
    data[table] = service.csv_bytes(specs.SUPPORT_HEADERS[table], rows).decode()
    with pytest.raises(ValueError):
        service.validate_support_files(data)


def test_engineering_radio_codes_are_distinct_from_availability_technology():
    assert 70 in specs.TECHNOLOGIES and 70 not in specs.RADIO_TECHNOLOGIES
    assert 105 in specs.RADIO_TECHNOLOGIES and 105 not in specs.TECHNOLOGIES
    from app.bdc.rehearsal import supporting

    data = supporting()
    rows = service.read_csv(data["budgets"], specs.SUPPORT_HEADERS["budgets"])
    for row in rows:
        for key in [
            "allocation_ratio",
            "total_subcarriers",
            "subcarrier_spacing",
            "penetration_margin",
            "other_losses",
            "other_gains",
        ]:
            row[key] = ""
    data["budgets"] = service.csv_bytes(specs.SUPPORT_HEADERS["budgets"], rows).decode()
    assert service.validate_support_files(data)


@pytest.mark.parametrize("second", [",70,100,20,1,B", ",70,100,20,1,X"])
def test_location_export_conflicting_business_residential_claims_rejected(second):
    header = ",".join(specs.LOCATION_HEADERS) + "\n"
    content = (
        header
        + "131425,Synthetic,1000000121,70,100,20,1,R\n131425,Synthetic,1000000121"
        + second
        + "\n"
    )
    assert service.validate_external(ValidateFile(format="locations", content=content))[
        "errors"
    ]


def test_service_provider_null_identifier_keeps_required_header_and_distinct_br_offers():
    content = (
        ",".join(specs.LOCATION_HEADERS)
        + "\n,Synthetic,1000000121,70,100,20,1,R\n,Synthetic,1000000121,70,200,20,1,B\n"
    )
    assert (
        service.validate_external(ValidateFile(format="locations", content=content))[
            "status"
        ]
        == "schema_valid_only"
    )


def test_subscription_parser_normalizes_equivalent_speeds_for_duplicate_detection():
    content = (
        ",".join(specs.SUB_HEADERS)
        + "\n39039000100,70,100,20,1,1\n39039000100,70,100.0,20.00,1,1\n"
    )
    assert service.validate_external(
        ValidateFile(format="subscriptions", content=content)
    )["errors"]


@pytest.mark.parametrize("field", ["technology", "down", "up", "low_latency"])
def test_missing_availability_fields_are_not_coerced_to_zero_tiers(field):
    from app.bdc.contracts import Claim

    body = dict(
        operation_key=uuid4(),
        reason="Synthetic explicit field validation",
        expected_revision=1,
        location_id="1000000121",
        technology=70,
        down=100,
        up=20,
        low_latency=1,
        category="R",
        evidence=dict(
            method="field_verified",
            document_ids=[1],
            source_reference="Synthetic approved measurement evidence",
            observed_on="2026-06-01",
            operational_as_of="2026-06-01",
            facilities_based=True,
            arrangement="facilities_based_fixed",
            standard_installation=True,
            installation_business_days=7,
            network_extension_required=False,
            capacity_mbps=1000,
        ),
    )
    body[field] = None
    with pytest.raises(ValidationError):
        Claim(**body)


def matching_stub(monkeypatch, exact=False):
    # Opaque unit-test row labels, not fabricated FCC-assigned Location IDs.
    from app.bdc.models import Fabric, Location

    a = SimpleNamespace(
        id=1, location_id="fixture-A", fabric_id=1, latitude=41.1, longitude=-84.2
    )
    b = SimpleNamespace(
        id=2, location_id="fixture-B", fabric_id=1, latitude=41.1001, longitude=-84.2001
    )

    class DB:
        calls = 0

        def get(self, kind, id):
            if kind is Fabric:
                return SimpleNamespace(retention_until=date(2099, 1, 1))
            if kind is Location:
                return a if id == 1 else b
            return SimpleNamespace(id=id)

        def scalars(self, query):
            self.calls += 1
            return [a] if exact else ([] if self.calls % 2 else [a, b])

    monkeypatch.setattr(service, "address_key", lambda *args: "unit-test-only-index")
    return DB()


def test_multiple_geographic_candidates_remain_ambiguous_and_unapproved(monkeypatch):
    from app.bdc.contracts import Candidate

    db = matching_stub(monkeypatch)
    result = service.candidates(
        db,
        Candidate(
            fabric_id=1, address="Fictional address", latitude=41.1, longitude=-84.2
        ),
    )
    assert result["state"] == "ambiguous" and result["automatic_approval"] is False
    assert all(
        x["geographic_match"] and not x["address_and_unit_match"]
        for x in result["items"]
    )


@pytest.mark.parametrize(
    "confidence,exact,location_id",
    [("address_and_unit", False, 2), ("geographic_candidate", True, 1)],
)
def test_match_confidence_cannot_overstate_actual_evidence(
    monkeypatch, confidence, exact, location_id
):
    from app.bdc.contracts import Candidate, MatchInput

    db = matching_stub(monkeypatch, exact)
    request = Candidate(
        fabric_id=1,
        service_id=1,
        address="Fictional address",
        latitude=None if exact else 41.1,
        longitude=None if exact else -84.2,
    )
    preview = service.candidates(db, request)
    body = MatchInput(
        operation_key=uuid4(),
        reason="Synthetic explicit identity review",
        **request.model_dump(),
        location_id=location_id,
        candidate_digest=preview["digest"],
        confidence=confidence,
        explicit_identity_review=True,
    )
    with pytest.raises(ValueError):
        service.approve_match(db, SimpleNamespace(id=1), body)
