"""Versioned per-sample alert projection. Raw telemetry remains authoritative.

The database enforces raw/derived integrity on every write. Reads compare
transactional guards and observation time; invalid/old data uses legacy parsing.
"""

from copy import deepcopy
from types import SimpleNamespace
import json
import math
import hashlib
import sys
from pathlib import Path
from importlib.metadata import version
from datetime import datetime, timezone
from sqlalchemy import Text, cast, func, literal, and_
from pydantic_core import SchemaValidator, core_schema

VERSION = 1


def validator_identity():
    # Fail closed across source/runtime/dependency upgrades, not just schema versions.
    app = Path(__file__).resolve().parents[1]
    sources = sorted(app.rglob("*.py"))
    if not sources:
        raise RuntimeError("Readable normalization source identity required")
    digest = hashlib.sha256()
    for file in sources:
        digest.update(
            file.relative_to(app).as_posix().encode()
            + b"\0"
            + file.read_bytes()
            + b"\0"
        )
    digest.update((app.parent / "requirements.lock").read_bytes())
    digest.update(
        (sys.version + version("pydantic") + version("pydantic_core")).encode()
    )
    return digest.hexdigest()


VALIDATOR_ID = validator_identity()


class InvalidProjection(ValueError):
    pass


def _json_reader():
    """Compile shape checks, never cache an observation or a decoded result."""
    def record(fields):
        return core_schema.typed_dict_schema(
            {
                key: core_schema.typed_dict_field(schema, required=True)
                for key, schema in fields.items()
            },
            strict=True,
            extra_behavior="forbid",
        )

    # Preserve integer types within the JSON parser's exact native range.
    # Larger integers and all other legacy representations take the original
    # stdlib/guard path rather than being rounded, coerced or rejected here.
    finite = core_schema.union_schema(
        [
            core_schema.int_schema(strict=True, ge=-(2**63), le=2**64 - 1),
            core_schema.float_schema(strict=True, allow_inf_nan=False),
        ],
        mode="left_to_right",
    )
    context_value = core_schema.nullable_schema(core_schema.union_schema(
        [
            core_schema.str_schema(strict=True),
            core_schema.int_schema(strict=True),
            core_schema.float_schema(strict=True, allow_inf_nan=False),
        ],
        mode="left_to_right",
    ))
    point = record({
        "series": core_schema.str_schema(strict=True),
        "metrics": core_schema.dict_schema(
            core_schema.str_schema(strict=True),
            core_schema.nullable_schema(finite), strict=True,
        ),
        "radio_status": core_schema.nullable_schema(core_schema.str_schema(strict=True)),
        "context": core_schema.nullable_schema(
            core_schema.tuple_variable_schema(context_value, strict=True)
        ),
        "link_id": core_schema.nullable_schema(core_schema.int_schema(strict=True)),
        "ethernet_status": core_schema.nullable_schema(core_schema.str_schema(strict=True)),
    })
    return SchemaValidator(record({
        "version": core_schema.chain_schema([
            core_schema.int_schema(strict=True), core_schema.literal_schema([VERSION]),
        ]),
        "validator": core_schema.chain_schema([
            core_schema.str_schema(strict=True), core_schema.literal_schema([VALIDATOR_ID]),
        ]),
        "points": core_schema.list_schema(point, strict=True, max_length=65),
    }), config=core_schema.CoreConfig(cache_strings="keys"))


_JSON_READER = _json_reader()


def digest_expression(raw, projection):
    return func.sha256(
        func.convert_to(
            cast(raw, Text) + literal("\n") + cast(projection, Text), "UTF8"
        )
    )


def _facts(sample):
    from app.services.monitoring_alerts import vectors

    points = vectors(sample)
    if not points:
        return None
    return {
        "version": VERSION,
        "validator": VALIDATOR_ID,
        "points": [
            {k: v for k, v in point.items() if k not in {"at", "source_id"}}
            for point in points
        ],
    }


def payload(sample):
    # Backfill callers hold the row lock; keep validator inputs detached.
    return _facts(
        SimpleNamespace(
            id=sample.id,
            sampled_at=sample.sampled_at,
            raw_data=deepcopy(sample.raw_data),
        )
    )


def populate(sample):
    at = sample.sampled_at
    # PostgreSQL interprets naive/default timestamps using session configuration.
    # Keep the canonical raw path instead of assuming UTC before INSERT defaults.
    if (
        not isinstance(at, datetime)
        or at.tzinfo is None
        or at.utcoffset() is None
        or not isinstance(sample.raw_data, dict)
    ):
        sample.alert_projection = sample.alert_projection_at = (
            sample.alert_projection_digest
        ) = None
        return
    try:
        # Immutable standard JSON captures exactly the input we validate. A custom
        # database encoder may change bytes, but cannot reseal a different value.
        raw_text = json.dumps(sample.raw_data)
        canonical = json.loads(raw_text)
        derived = _facts(
            SimpleNamespace(id=sample.id, sampled_at=at, raw_data=canonical)
        )
        seal = (
            hashlib.sha256(
                (raw_text + "\n" + json.dumps(derived)).encode("utf8")
            ).digest()
            if derived
            else None
        )
    except (TypeError, ValueError, OverflowError, RecursionError):
        # Leave unsupported raw serialization to its original ORM error path.
        derived = seal = None
    sample.alert_projection = derived
    sample.alert_projection_at = at if derived else None
    sample.alert_projection_digest = seal


def valid_expression():
    from app.models.entities import TelemetrySample as T

    return and_(
        T.alert_projection_validator == VALIDATOR_ID,
        T.alert_projection_at == T.sampled_at,
        T.alert_projection_digest == T.alert_projection_guard_digest,
    )


def decode(row):
    payload = row.verified_projection
    if not isinstance(payload, str):
        return _decode_mapping(row, payload)
    try:
        parsed = _JSON_READER.validate_json(payload)
    except ValueError:
        # Keep every old shape/type/finite guard and raw-data fallback. In
        # particular, stdlib NaN identity in legacy contexts affects resets;
        # do not normalize it with another parser or narrow legacy statuses.
        try:
            legacy = json.loads(payload)
        except json.JSONDecodeError:
            # Keep read_vectors()' canonical raw reread signal even for a
            # malformed text row supplied by a fixture or damaged adapter.
            raise InvalidProjection("Invalid projection JSON") from None
        return _decode_mapping(row, legacy)
    points = parsed["points"]
    if points:
        from app.services.rf_analytics_queries import utc

        at = utc(row.sampled_at)
        for point in points:
            point["at"] = at
            point["source_id"] = row.id
    # The row holds immutable JSON text. Every point/metrics dictionary above
    # was newly parsed and validated in this call; callers cannot poison a
    # later read. There is no mutable 'already validated' marker or data cache.
    return points


def _decode_mapping(row, payload):
    from app.services.rf_analytics_queries import utc

    if (
        not isinstance(payload, dict)
        or set(payload) != {"version", "validator", "points"}
        or type(payload["version"]) is not int
        or payload["version"] != VERSION
        or payload.get("validator") != VALIDATOR_ID
    ):
        raise InvalidProjection("Unsupported projection")
    points = payload["points"]
    if not isinstance(points, list) or len(points) > 65:
        raise InvalidProjection("Invalid projection shape")
    out = []
    for point in points:
        if not isinstance(point, dict) or set(point) != {
            "series",
            "metrics",
            "radio_status",
            "context",
            "link_id",
            "ethernet_status",
        }:
            raise InvalidProjection("Invalid projection point")
        if not isinstance(point["series"], str) or not isinstance(
            point["metrics"], dict
        ):
            raise InvalidProjection("Invalid projection facts")
        if any(
            v is not None and (type(v) not in (int, float) or not math.isfinite(v))
            for v in point["metrics"].values()
        ):
            raise InvalidProjection("Invalid projection measurement")
        context = point["context"]
        if context is not None and (
            not isinstance(context, list)
            or any(v is not None and type(v) not in (str, int, float) for v in context)
        ):
            raise InvalidProjection("Invalid projection context")
        out.append(
            dict(
                point,
                metrics=dict(point["metrics"]),
                context=tuple(context) if context is not None else None,
                at=utc(row.sampled_at),
                source_id=row.id,
            )
        )
    return out
