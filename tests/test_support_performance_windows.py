"""Real subprocess handshake and rejection cases; no fake benchmark results."""

import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "mature_stream", ROOT / "scripts/support/mature_stream.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def child(tmp_path, content):
    p = tmp_path / "child.py"
    p.write_text(content)
    return [sys.executable, str(p)]


def test_five_independent_windows_start_after_seed_and_stop_before_next_seed(tmp_path):
    calls = []
    code = """import json,sys
for depth in (0,60,100,1000,2000):
 print(json.dumps({'mature_support_phase':'ready','depth':depth}),flush=True)
 assert sys.stdin.readline()=='CONTINUE\\n'
 print(json.dumps({'seed_samples_per_device':depth,'synthetic_protocol_test':True}),flush=True)
 print(json.dumps({'mature_support_phase':'complete','depth':depth}),flush=True)
 assert sys.stdin.readline()=='CONTINUE\\n'
"""

    def start(depth):
        calls.append(("start", depth))
        return "owned-" + str(depth)

    def finish(depth, name):
        assert name == "owned-" + str(depth)
        calls.append(("finish", depth))

    r = module.stream(child(tmp_path, code), start, finish, timeout=10)
    assert r.returncode == 0, r.stderr
    assert [
        json.loads(x)["seed_samples_per_device"] for x in r.stdout.splitlines()
    ] == list(module.DEPTHS)
    assert calls == [
        (kind, depth) for depth in module.DEPTHS for kind in ("start", "finish")
    ]


def test_failed_measurement_retains_completed_report_and_stops_only_owned_fixture(
    tmp_path,
):
    stopped = []
    code = """import json,sys
print(json.dumps({'mature_support_phase':'ready','depth':0}),flush=True)
assert sys.stdin.readline()=='CONTINUE\\n'
print(json.dumps({'seed_samples_per_device':0,'synthetic_protocol_test':True}),flush=True)
sys.exit(7)
"""
    r = module.stream(
        child(tmp_path, code),
        lambda d: "owned",
        lambda d, n: stopped.append((d, n)),
        timeout=10,
    )
    assert r.returncode != 0
    assert len(r.stdout.splitlines()) == 1
    assert stopped == [(0, "owned")]


def test_unapproved_depth_cannot_start_a_fixture(tmp_path):
    called = []
    code = (
        "import json; print(json.dumps({'mature_support_phase':'ready','depth':999}))"
    )
    r = module.stream(
        child(tmp_path, code),
        lambda d: called.append(d),
        lambda *a: called.append(a),
        timeout=10,
    )
    assert r.returncode != 0 and not called


def test_missing_handshake_times_out_without_claiming_a_measurement(tmp_path):
    r = module.stream(
        child(tmp_path, "import time; time.sleep(5)"),
        lambda d: "owned",
        lambda *a: None,
        timeout=0.1,
    )
    assert r.returncode != 0 and not r.stdout.strip()


def test_fixture_caps_and_original_benchmarks_remain_intact():
    source = (ROOT / "backend/app/customer_support/load_fixture.py").read_text()
    assert "global_hourly_messages=200" in source
    assert "timedelta(minutes=30)" in source
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert (
        "--output pilot-performance-evidence/benchmark.json --require-target --support-load"
        in ci
    )
    assert (
        "--output pilot-performance-evidence/soak.json --soak --require-target --support-load"
        in ci
    )
