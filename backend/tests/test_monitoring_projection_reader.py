"""One-pass JSON reader against the frozen pre-optimization guard algorithm."""
import ast
import copy
import json
import math
import random
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import monitoring_projection as projection


@pytest.fixture(scope="module")
def frozen_decode():
    source = subprocess.check_output(
        ["git", "show", "0c8ba80e958bd4958df483ac7a60e8493c910c81:backend/app/services/monitoring_projection.py"],
        cwd=Path(__file__).resolve().parents[2], text=True, timeout=10,
    )
    function = next(n for n in ast.parse(source).body
                    if isinstance(n, ast.FunctionDef) and n.name == "decode")
    namespace = {
        "math": math, "VERSION": projection.VERSION,
        "VALIDATOR_ID": projection.VALIDATOR_ID,
        "InvalidProjection": projection.InvalidProjection,
    }
    exec(compile(ast.Module(body=[function], type_ignores=[]), "frozen_0c_projection", "exec"), namespace)
    return namespace["decode"]


def payload():
    return {
        "version": projection.VERSION, "validator": projection.VALIDATOR_ID,
        "points": [{
            "series": "radio", "metrics": {"signal": -61.5, "uptime": 100, "missing": None},
            "radio_status": "up", "context": ["mapping", 5800., 20., None],
            "link_id": None, "ethernet_status": "up",
        }],
    }


def outcome(raw, decoder, *, text=False):
    row = SimpleNamespace(
        id=7, sampled_at=datetime(2026, 12, 12, tzinfo=timezone(timedelta(hours=-5))),
        verified_projection=raw if text else json.loads(raw),
    )
    try:
        return "OK", json.dumps(decoder(row), sort_keys=True, default=str, allow_nan=True)
    except Exception as error:
        return "ERROR", type(error).__name__


def test_json_reader_matches_frozen_shapes_types_and_numeric_precision(frozen_decode):
    cases = []
    base = payload()
    for count in [0, 1, 2, 65, 66]:
        item = copy.deepcopy(base); item["points"] *= count
        cases.append(json.dumps(item))
    for key in base:
        item = copy.deepcopy(base); del item[key]
        cases.append(json.dumps(item))
    for key in base["points"][0]:
        item = copy.deepcopy(base); del item["points"][0][key]
        cases.append(json.dumps(item))
    values = [None, True, False, 0, 1, 1., "1", [], {}, "wrong", 2**64,
              10**100, 10**1000, -0., float("nan"), float("inf"), "\ud800"]
    for value in values:
        for key in base:
            item = copy.deepcopy(base); item[key] = value
            cases.append(json.dumps(item))
        for key in base["points"][0]:
            item = copy.deepcopy(base); item["points"][0][key] = value
            cases.append(json.dumps(item))
        for field, value2 in [("metrics", {"signal": value}), ("context", [value])]:
            item = copy.deepcopy(base); item["points"][0][field] = value2
            cases.append(json.dumps(item))
    rng = random.Random(140)
    for _ in range(10000):
        item = copy.deepcopy(base)
        item["points"][0]["metrics"]["signal"] = rng.uniform(-1, 1) * 10**rng.randint(-308, 308)
        cases.append(json.dumps(item))
    for raw in cases:
        assert outcome(raw, projection.decode, text=True) == outcome(raw, frozen_decode), raw


def test_text_results_are_fresh_and_never_trust_a_mutable_cached_object(monkeypatch):
    raw = json.dumps(payload())
    row = SimpleNamespace(id=7, sampled_at=datetime.now(timezone.utc), verified_projection=raw)
    calls = []
    original = projection._JSON_READER

    class CountReader:
        def validate_json(self, value):
            calls.append(value)
            return original.validate_json(value)

    monkeypatch.setattr(projection, "_JSON_READER", CountReader())
    first = projection.decode(row)
    first[0]["metrics"]["signal"] = 999
    first.append({"untrusted": "caller mutation"})
    second = projection.decode(row)
    assert len(second) == 1 and second[0]["metrics"]["signal"] == -61.5
    assert row.verified_projection == raw and calls == [raw, raw]
    assert isinstance(second[0]["context"], tuple)


def test_happy_text_path_validates_once_without_legacy_parse_or_copy(monkeypatch):
    def reject_legacy(*args):
        raise AssertionError("The supported shape must use the one-pass reader")
    monkeypatch.setattr(projection, "_decode_mapping", reject_legacy)
    result = projection.decode(SimpleNamespace(
        id=7, sampled_at=datetime.now(timezone.utc), verified_projection=json.dumps(payload()),
    ))
    assert result[0]["metrics"]["signal"] == -61.5


def test_legacy_nonfinite_context_preserves_identity_and_reset_semantics():
    item = payload(); item["points"][0]["context"] = [float("nan")]
    row = SimpleNamespace(id=7, sampled_at=datetime.now(timezone.utc), verified_projection=json.dumps(item))
    first, second = projection.decode(row), projection.decode(row)
    assert first[0]["context"][0] is second[0]["context"][0]
    assert first[0]["context"] == second[0]["context"]


@pytest.mark.parametrize("value", [None, True, [], {}, {"version": True, "points": []}])
def test_bad_text_header_rejects_before_accessing_missing_row_identity(value):
    with pytest.raises(projection.InvalidProjection):
        projection.decode(SimpleNamespace(verified_projection=json.dumps(value)))


def test_empty_projection_does_not_require_timestamp_or_identity():
    item = payload(); item["points"] = []
    assert projection.decode(SimpleNamespace(verified_projection=json.dumps(item))) == []


@pytest.mark.parametrize("raw", ["", "not-json", "{", '{"version":1'])
def test_malformed_projection_text_keeps_canonical_raw_fallback_signal(raw):
    with pytest.raises(projection.InvalidProjection):
        projection.decode(SimpleNamespace(verified_projection=raw))


@pytest.mark.parametrize("where", ["root", "point"])
def test_extra_fields_are_rejected(where):
    item = payload()
    (item if where == "root" else item["points"][0])["unreviewed"] = "extra"
    with pytest.raises(projection.InvalidProjection):
        projection.decode(SimpleNamespace(verified_projection=json.dumps(item)))
