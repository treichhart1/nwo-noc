from qualification_fixtures import companion
"""Unit-only synthetic qualification records; never real release evidence."""

import copy
from pathlib import Path
import importlib.util
import sys
import pytest
from test_release_candidate_package import fixture
from test_monitoring_performance_gate import evidence as standard
from test_release_hardening import evidence as sustained

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/release"))
from collect_qualification import validate, host_run, HOST_CHECKS, JOBS, PHASES, REPORTS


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
    result['long_duration']['records'][0]['combined_workload']=companion(500,cycles=1800,gets=288)
    result['combined']=copy.deepcopy(result['long_duration'])
    combined=result['combined'];combined.update(combined_diagnostic=True,combined_result='PASS')
    row=combined['records'][0]
    row.update(sustained=True,scheduled_interval_seconds=30,wall_seconds=1780,samples_and_unique_receipts=60000)
    row['rounds']=row['rounds'][:60];combined['records']=[]
    for count in (500,1000,2500):
        r=copy.deepcopy(row)
        for measured in r['rounds']:measured['combined_customer_mappings']=count
        r['combined_workload']=companion(count)
        combined['records'].append(r)
    environment=combined['execution_environment']
    result['combined_repeat']=copy.deepcopy(combined)
    for n,mode in enumerate(('combined','combined_repeat')):
        result[mode]['combined_execution_proofs']=[{'customer_mappings':c,'execution_environment':environment,'input_sha256':f'{n}-{c}'} for c in (500,1000,2500)]
    result['standard']=standard();result['sustained']=sustained()
    for mode in ('standard','sustained'):
        result[mode].update(source_commit='a'*40,source_tree='b'*40,verified_backend_source=True,
                            support_load_limits={'cpus':0.25},support_load={'status':'PASS'})
    images={'backend':'sha256:'+'0'*64,'postgres':'sha256:'+'2'*64}
    for mode in REPORTS:result[mode].update(images)
    inputs={'source_commit':'a'*40,**{role:{'image_id':value} for role,value in images.items()}}
    result['host_runs']={phase:{
        'execution':{'status':'PASS','phase':phase,'source_commit':'a'*40,'source_tree':'b'*40,'results':[{'return_code':0} for _ in range(count)]},
        'preflight':{'status':'PASS','phase':phase,'checks':[{'check':c,'status':'PASS','evidence':copy.deepcopy(inputs)} for c in sorted(HOST_CHECKS)]},
        'files':{}} for phase,count in PHASES.items()}
    return result


def bind(p, commit, tree):
    for mode in REPORTS:
        p[mode].update(source_commit=commit, source_tree=tree)
    for run in p["host_runs"].values():
        run["execution"].update(source_commit=commit, source_tree=tree)
        for check in run["preflight"]["checks"]:
            check["evidence"]["source_commit"] = commit
    for row in p["workflows"]:
        row["workflow"]["head_sha"] = commit
    return p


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

    assert pkg.VERSION == "noc-140f-unqualified"


def test_package_never_accepts_failed_ci_qualification(fixture):
    from test_release_candidate_package import pkg, git

    root, evidence, folder = fixture
    p = proof()
    p["workflows"][0]["jobs"][0]["conclusion"] = "failure"
    bind(p, git(root, "rev-parse", "HEAD"), git(root, "rev-parse", "HEAD^{tree}"))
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
    bind(p, git(root, "rev-parse", "HEAD"), git(root, "rev-parse", "HEAD^{tree}"))
    path = folder / "synthetic-qualification.json"
    path.write_text(json.dumps(p))
    result = pkg.assemble(
        root, evidence, folder / "synthetic-qualified-package", qualification=path
    )
    assert result["version"] == "noc-140-rc.2"
    assert result["production_authorized"] is False
    assert result["performance_qualification"]["status"] == "HOST RESULTS VERIFIED; OWNER REVIEW REQUIRED"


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


@pytest.mark.parametrize("role", ["backend", "postgres"])
def test_unscanned_diagnostic_image_cannot_qualify_rc2(fixture, role):
    from test_release_candidate_package import pkg, git
    import json

    root, evidence, folder = fixture
    p = proof()
    bind(p, git(root, "rev-parse", "HEAD"), git(root, "rev-parse", "HEAD^{tree}"))
    # Consistent host evidence, but for an image that this source never scanned.
    for mode in REPORTS:
        p[mode][role] = "sha256:" + "f" * 64
    for run in p["host_runs"].values():
        for check in run["preflight"]["checks"]:
            check["evidence"][role]["image_id"] = "sha256:" + "f" * 64
    # A clean-looking summary is insufficient without exact indexed raw scan,
    # SPDX hashes and matching-source build provenance for the actual image.
    path = evidence / "images/summary.json"
    summaries = json.loads(path.read_text())
    summaries.append(
        {
            "image_id": "sha256:" + "f" * 64,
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


@pytest.mark.parametrize("mode", sorted(REPORTS))
@pytest.mark.parametrize("defect", ["absent", "other_commit", "other_tree", "unverified_source", "other_image"])
def test_every_host_report_is_mandatory_and_bound_to_one_source_and_image(mode, defect):
    p = proof()
    if defect == "absent":
        del p[mode]
    if defect == "other_commit":
        p[mode]["source_commit"] = "c" * 40
    if defect == "other_tree":
        p[mode]["source_tree"] = "c" * 40
    if defect == "unverified_source":
        p[mode]["verified_backend_source"] = False
    if defect == "other_image":
        p[mode]["backend"] = "sha256:" + "e" * 64
    with pytest.raises(ValueError):
        validate(p, "a" * 40)


@pytest.mark.parametrize("mode", ["standard", "sustained", "combined", "combined_repeat"])
def test_one_slow_host_round_cannot_qualify(mode):
    p = proof()
    p[mode]["records"][-1]["rounds"][2]["elapsed_seconds"] = 15.001
    with pytest.raises(ValueError):
        validate(p, "a" * 40)


@pytest.mark.parametrize("phase", sorted(PHASES))
@pytest.mark.parametrize("defect", ["absent", "failed", "return_code", "short", "blocked", "check_missing", "check_blocked", "commit", "image"])
def test_every_dedicated_host_phase_must_pass_on_a_qualified_host(phase, defect):
    p = proof()
    run = p["host_runs"][phase]
    if defect == "absent":
        del p["host_runs"][phase]
    if defect == "failed":
        run["execution"]["status"] = "FAIL"
    if defect == "return_code":
        run["execution"]["results"][0]["return_code"] = 1
    if defect == "short":
        run["execution"]["results"].pop()
    if defect == "blocked":
        run["preflight"]["status"] = "BLOCKED"
    if defect == "check_missing":
        run["preflight"]["checks"].pop()
    if defect == "check_blocked":
        run["preflight"]["checks"][0]["status"] = "BLOCKED"
    if defect == "commit":
        run["execution"]["source_commit"] = "c" * 40
    if defect == "image":
        for check in run["preflight"]["checks"]:
            check["evidence"]["postgres"]["image_id"] = "sha256:" + "e" * 64
    with pytest.raises(ValueError):
        validate(p, "a" * 40)


@pytest.mark.parametrize("defect", ["copied_run", "no_inputs", "no_support_load"])
def test_combined_needs_two_independent_runs_and_original_needs_its_support_load(defect):
    p = proof()
    if defect == "copied_run":
        p["combined_repeat"] = copy.deepcopy(p["combined"])
    if defect == "no_inputs":
        p["combined_repeat"].pop("combined_execution_proofs")
    if defect == "no_support_load":
        p["sustained"].pop("support_load_limits")
    with pytest.raises(ValueError):
        validate(p, "a" * 40)


def test_host_run_directory_rejects_altered_missing_or_added_files(tmp_path):
    import hashlib, json

    names = ["execution.json", "preflight.json", "standard.json", "sustained.json", "mature.json", "command-0.log"]
    for name in names:
        (tmp_path / name).write_text(json.dumps({"name": name}))
    (tmp_path / "SHA256SUMS").write_text(
        "".join(hashlib.sha256((tmp_path / n).read_bytes()).hexdigest() + "  " + n + "\n" for n in names)
    )
    reports, run = host_run(tmp_path, "original")
    assert set(reports) == {"standard", "sustained", "mature"} and run["execution"] == {"name": "execution.json"}
    (tmp_path / "extra.json").write_text("{}")
    with pytest.raises(ValueError, match="unlisted"):
        host_run(tmp_path, "original")
    (tmp_path / "extra.json").unlink()
    (tmp_path / "standard.json").write_text("{}")
    with pytest.raises(ValueError, match="Altered"):
        host_run(tmp_path, "original")
    (tmp_path / "standard.json").unlink()
    with pytest.raises(ValueError, match="Missing"):
        host_run(tmp_path, "original")


def test_collector_expects_exactly_the_checks_the_real_preflight_reports(tmp_path, monkeypatch):
    """Runs the real preflight with every host read refused, so all check names are reported."""
    import qualification_preflight as preflight

    monkeypatch.setattr(preflight, "inputs", lambda *a, **k: {"backend": {"image_id": "x"}})
    monkeypatch.setattr(preflight, "read_host", lambda: {"cpus": 1})
    monkeypatch.setattr(preflight.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("refused")))
    report = preflight.preflight(tmp_path / "inputs.json", tmp_path, "original", probe=False)
    assert report["status"] == "BLOCKED"
    assert {row["check"] for row in report["checks"]} == HOST_CHECKS


def at_500(value):
    """The same unit record as a 500-device measurement; shares nothing with real evidence."""
    value = copy.deepcopy(value)
    for mode in REPORTS:
        value[mode]["target_devices"] = 500
        value[mode]["records"] = [r for r in value[mode]["records"] if r["devices"] != (500 if mode == "standard" else 0)]
        for row in value[mode]["records"]:
            if row["devices"] != 1000:
                continue
            row["devices"] = 500
            row["samples_and_unique_receipts"] = row.get("samples_and_unique_receipts", 0) // 2
            for r in row["rounds"]:
                r["samples"] = 500
                if "phase_profile_inclusive" in r:
                    r["phase_profile_inclusive"]["durability.fsync"]["calls"] = 1500
                for key in ("samples", "receipts"):
                    if key in r.get("stability", {}):
                        r["stability"][key] //= 2
    for phase in PHASES:
        value["host_runs"][phase]["execution"]["devices"] = 500
        next(c for c in value["host_runs"][phase]["preflight"]["checks"] if c["check"] == "reviewed_inputs_and_lifetime")["evidence"]["devices"] = 500
    return value


def test_500_device_class_is_complete_on_its_own_and_never_proves_1000():
    small, full = at_500(proof()), proof()
    assert validate(small, "a" * 40, 500) and validate(full, "a" * 40)
    for value, devices in ((small, 1000), (full, 500), (small, 250)):
        with pytest.raises(ValueError):
            validate(value, "a" * 40, devices)


@pytest.mark.parametrize("mode", sorted(REPORTS))
def test_500_device_class_keeps_every_limit_and_cannot_be_mixed(mode):
    slow = at_500(proof())
    row = next(r for r in slow[mode]["records"] if r["devices"] == 500)
    row["rounds"][-1]["elapsed_seconds"] = 15.01
    mixed = at_500(proof())
    mixed[mode] = proof()[mode]
    relabelled = proof()
    relabelled[mode]["target_devices"] = 500
    for value, devices in ((slow, 500), (mixed, 500), (relabelled, 500), (relabelled, 1000)):
        with pytest.raises(ValueError):
            validate(value, "a" * 40, devices)


@pytest.mark.parametrize("phase", sorted(PHASES))
def test_host_phase_must_have_run_for_the_claimed_device_count(phase):
    for part in ("execution", "preflight"):
        value = at_500(proof())
        run = value["host_runs"][phase]
        target = run["execution"] if part == "execution" else next(c for c in run["preflight"]["checks"] if c["check"] == "reviewed_inputs_and_lifetime")["evidence"]
        target["devices"] = 1000
        with pytest.raises(ValueError):
            validate(value, "a" * 40, 500)
