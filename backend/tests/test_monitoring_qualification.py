"""Unit-only synthetic qualification records; never real release evidence."""

import copy
from pathlib import Path
import importlib.util
import sys
import pytest
from test_release_candidate_package import fixture

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/release"))
from collect_qualification import validate, JOBS


def proof():
    rows = []
    for n in range(1, 722):
        rows.append(
            {
                "round": n,
                "elapsed_seconds": 10,
                "samples": 1000,
                "phase_profile_inclusive": {"durability.fsync": {"calls": 3000}},
                "stability": {
                    "samples": 1000000 + n * 1000,
                    "receipts": 1000000 + n * 1000,
                    "leased": 0,
                    "due": 0,
                    "outbox": 0,
                    "incorrect_device_counts": 0,
                    "duplicate_sample_slots": 0,
                    "incorrect_receipt_devices": 0,
                },
                "runtime_diagnostics": {
                    "pool": {"checked_out": 0, "checkouts": 10, "checkins": 10}
                },
            }
        )
    result = {
        "long_duration": {
            "source_commit": "a" * 40,
            "source_tree": "b" * 40,
            "verified_backend_source": True,
            "diagnostic_integrity": "PASS",
            "target_status": "NOT TESTED",
            "extended_diagnostic": True,
            "limits": {
                "backend_cpus": 2,
                "backend_memory_mib": 768,
                "database_cpus": 2,
                "database_memory_mib": 1024,
                "polling_threads": 8,
                "pool_size": 10,
            },
            "postgres_settings": [
                "fsync=on",
                "full_page_writes=on",
                "synchronous_commit=on",
            ],
            "volume_filesystems": {
                "postgres": "ext4",
                "monitoring_outbox": "ext4",
            },
            "execution_environment": {
                "host": {"cgroup_version":"2", "cgroup_driver":"systemd", "cpus":4},
                "containers": {
                    "backend": {"configured_nanocpus":2000000000,"configured_memory":805306368,"cpu_max":"200000 100000","memory_max":"805306368"},
                    "postgres": {"configured_nanocpus":2000000000,"configured_memory":1073741824,"cpu_max":"200000 100000","memory_max":"1073741824"},
                },
            },
            "records": [
                {
                    "devices": 1000,
                    "sites": 40,
                    "concurrency": 8,
                    "wall_seconds": 21610,
                    "seed_samples_per_device": 1000,
                    "samples_and_unique_receipts": 721000,
                    "rounds": rows,
                }
            ],
        },
        "workflows": [],
    }
    result["mature"] = {
        "source_commit": "a" * 40,
        "source_tree": "b" * 40,
        "verified_backend_source": True,
        "target_status": "NOT TESTED",
        "mature_diagnostic": True,
        "records": [],
    }
    for depth in [0, 60, 100, 1000, 2000]:
        rounds = copy.deepcopy(rows[:6])
        for n, row in enumerate(rounds, 1):
            row["stability"]["samples"] = row["stability"]["receipts"] = (
                depth + n
            ) * 1000
        result["mature"]["records"].append(
            {
                "seed_samples_per_device": depth,
                "devices": 1000,
                "sites": 40,
                "rounds": rounds,
            }
        )
    for mode in ("long_duration", "mature"):
        result[mode]["backend"] = "sha256:" + "0" * 64
        result[mode]["postgres"] = "sha256:" + "2" * 64
    for n, event in enumerate(["push", "pull_request"], 1):
        result["workflows"].append(
            {
                "workflow": {
                    "id": n,
                    "head_sha": "a" * 40,
                    "status": "completed",
                    "conclusion": "success",
                    "run_attempt": 1,
                    "path": ".github/workflows/ci.yml",
                    "head_repository": {"full_name": "treichhart1/nwo-noc"},
                    "event": event,
                },
                "jobs": [
                    {
                        "name": j,
                        "status": "completed",
                        "conclusion": "success",
                        "run_id": n,
                    }
                    for j in JOBS
                ],
            }
        )
    result['combined']=copy.deepcopy(result['long_duration'])
    combined=result['combined'];combined.update(combined_diagnostic=True,combined_result='PASS')
    row=combined['records'][0]
    row.update(sustained=True,scheduled_interval_seconds=30,wall_seconds=1780,samples_and_unique_receipts=60000)
    row['rounds']=row['rounds'][:60];combined['records']=[]
    for count in (500,1000,2500):
        r=copy.deepcopy(row)
        for measured in r['rounds']:measured['combined_customer_mappings']=count
        r['combined_workload']={'customer_mappings':count,'successful_authentications':4,'worker_threads':1,'dashboard_http_concurrency':1,'database_pool_size':1,'pool_checked_out_at_stop':0,'same_backend_resource_limit':True,'fixture_http_requests':24,'errors':[],
            'cycles':[{'dashboard_http_seconds':0.02,'canonical_tickets':1,'summary':{'active_services':count,'active_customers':count,'counts_reconciled':True}} for _ in range(178)]}
        combined['records'].append(r)
    return result


def test_synthetic_complete_proof_validates():
    assert validate(proof(), "a" * 40)


@pytest.mark.parametrize(
    "defect",
    [
        "head",
        "failed_job",
        "missing_job",
        "rerun",
        "same_event",
        "short_duration",
        "missing_round",
        "slow_round",
        "lost_receipt",
        "pool_leak",
        "ram",
        "weaker_durability",
        "wrong_source",
    ],
)
def test_premature_or_unsafe_rc2_rejected(defect):
    p = proof()
    long = p["long_duration"]
    r = long["records"][0]
    if defect == "head":
        p["workflows"][0]["workflow"]["head_sha"] = "c" * 40
    if defect == "failed_job":
        p["workflows"][0]["jobs"][0]["conclusion"] = "failure"
    if defect == "missing_job":
        p["workflows"][0]["jobs"].pop()
    if defect == "rerun":
        p["workflows"][0]["workflow"]["run_attempt"] = 2
    if defect == "same_event":
        p["workflows"][0]["workflow"]["event"] = "pull_request"
    if defect == "short_duration":
        r["wall_seconds"] = 3600
    if defect == "missing_round":
        r["rounds"].pop()
    if defect == "slow_round":
        r["rounds"][350]["elapsed_seconds"] = 15.01
    if defect == "lost_receipt":
        r["rounds"][350]["stability"]["receipts"] -= 1
    if defect == "pool_leak":
        r["rounds"][350]["runtime_diagnostics"]["pool"]["checked_out"] = 1
    if defect == "ram":
        long["volume_filesystems"]["postgres"] = "tmpfs"
    if defect == "weaker_durability":
        long["postgres_settings"].remove("fsync=on")
    if defect == "wrong_source":
        long["source_commit"] = "c" * 40
    with pytest.raises(ValueError):
        validate(p, "a" * 40)


def test_unqualified_package_cannot_be_mislabeled_rc2():
    from test_release_candidate_package import pkg

    assert pkg.VERSION == "noc-140a-unqualified"


def test_package_never_accepts_failed_ci_qualification(fixture):
    from test_release_candidate_package import pkg, git

    root, evidence, folder = fixture
    p = proof()
    p["workflows"][0]["jobs"][0]["conclusion"] = "failure"
    p["long_duration"]["source_commit"] = p["mature"]["source_commit"] = p["combined"]["source_commit"] = git(
        root, "rev-parse", "HEAD"
    )
    for r in p["workflows"]:
        r["workflow"]["head_sha"] = git(root, "rev-parse", "HEAD")
    path = folder / "qualification.json"
    path.write_text(__import__("json").dumps(p))
    with pytest.raises(ValueError):
        pkg.assemble(root, evidence, folder / "denied", qualification=path)
    assert not (folder / "denied").exists()


def test_only_complete_synthetic_qualification_selects_rc2(fixture):
    """Mock test package only; this is not executed CI or six-hour evidence."""
    from test_release_candidate_package import pkg, git
    import json

    root, evidence, folder = fixture
    p = proof()
    commit = git(root, "rev-parse", "HEAD")
    p["long_duration"]["source_commit"] = p["mature"]["source_commit"] = p["combined"]["source_commit"] = commit
    p["long_duration"]["source_tree"] = p["mature"]["source_tree"] = p["combined"]["source_tree"] = git(
        root, "rev-parse", "HEAD^{tree}"
    )
    for r in p["workflows"]:
        r["workflow"]["head_sha"] = commit
    path = folder / "synthetic-qualification.json"
    path.write_text(json.dumps(p))
    result = pkg.assemble(
        root, evidence, folder / "synthetic-qualified-package", qualification=path
    )
    assert result["version"] == "noc-140-rc.2"
    assert result["production_authorized"] is False


@pytest.mark.parametrize(
    "defect",
    [
        "missing_profile",
        "slow_mature_round",
        "lost_mature_sample",
        "wrong_mature_source",
    ],
)
def test_incomplete_mature_evidence_rejects_qualification(defect):
    p = proof()
    if defect == "missing_profile":
        p["mature"]["records"].pop()
    if defect == "slow_mature_round":
        p["mature"]["records"][-1]["rounds"][0]["elapsed_seconds"] = 15.001
    if defect == "lost_mature_sample":
        p["mature"]["records"][2]["rounds"][0]["stability"]["samples"] -= 1
    if defect == "wrong_mature_source":
        p["mature"]["source_commit"] = "c" * 40
    with pytest.raises(ValueError):
        validate(p, "a" * 40)


@pytest.mark.parametrize("mode", ["long_duration", "mature", "combined"])
@pytest.mark.parametrize("role", ["backend", "postgres"])
def test_unscanned_diagnostic_image_cannot_qualify_rc2(fixture, mode, role):
    from test_release_candidate_package import pkg, git
    import json

    root, evidence, folder = fixture
    p = proof()
    commit = git(root, "rev-parse", "HEAD")
    tree = git(root, "rev-parse", "HEAD^{tree}")
    for name in ["long_duration", "mature", "combined"]:
        p[name]["source_commit"] = commit
        p[name]["source_tree"] = tree
    for row in p["workflows"]:
        row["workflow"]["head_sha"] = commit
    p[mode][role] = "sha256:" + "f" * 64
    # A clean-looking summary is insufficient without exact indexed raw scan,
    # SPDX hashes and matching-source build provenance for the actual image.
    path = evidence / "images/summary.json"
    summaries = json.loads(path.read_text())
    summaries.append(
        {
            "image_id": p[mode][role],
            "high": 0,
            "critical": 0,
            "total": 0,
            "status": "PASS",
        }
    )
    path.write_text(json.dumps(summaries))
    q = folder / "unscanned-qualification.json"
    q.write_text(json.dumps(p))
    with pytest.raises(ValueError, match="Diagnostic image"):
        pkg.assemble(root, evidence, folder / "denied-image", qualification=q)
    assert not (folder / "denied-image").exists()


def test_mutable_diagnostic_identity_rejected():
    p = proof()
    p["long_duration"]["backend"] = "backend:latest"
    with pytest.raises(ValueError, match="Immutable diagnostic"):
        validate(p, "a" * 40)


@pytest.mark.parametrize('filesystem',['overlay','xfs','tmpfs','ramfs',''])
def test_non_ext4_six_hour_evidence_cannot_qualify(filesystem):
    p=proof();p['long_duration']['volume_filesystems']['postgres']=filesystem
    with pytest.raises(ValueError,match='ext4'):validate(p,'a'*40)


@pytest.mark.parametrize('defect',['absent','no_driver','three_cpus','unlimited_cpu','wrong_memory','configured_mismatch'])
def test_unenforced_resource_claims_cannot_qualify(defect):
    p=proof();env=p['long_duration']['execution_environment']
    if defect=='absent':p['long_duration'].pop('execution_environment')
    if defect=='no_driver':env['host']['cgroup_driver']='none'
    if defect=='three_cpus':env['host']['cpus']=3
    if defect=='unlimited_cpu':env['containers']['backend']['cpu_max']='max 100000'
    if defect=='wrong_memory':env['containers']['postgres']['memory_max']='max'
    if defect=='configured_mismatch':env['containers']['backend']['configured_nanocpus']=4000000000
    with pytest.raises(ValueError):validate(p,'a'*40)
