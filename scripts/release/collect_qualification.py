"""Authenticated, read-only final evidence collection. Never release approval.

CI proves everything except round time. Performance comes only from the three phases that
qualification_runner.py executed on the dedicated host (docs/release/PERFORMANCE-POLICY.md).
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from qualified_environment import validate as validate_environment
from pilot_benchmark import require_acceptance,require_combined,require_mature,require_six_hour,require_soak

REPOSITORY = "treichhart1/nwo-noc"
JOBS = {
    "backend",
    "frontend",
    "dependency-security",
    "database-migrations",
    "compose-validation",
    "rf-postgres-integration",
    "WordPress public status acceptance",
    "WordPress signup and acquisition acceptance",
    "WordPress cancellation and retention acceptance",
    "Ubuntu 24.04 approved host package",
    "Ubuntu 24.04 isolated installation and recovery",
    "Independent Ubuntu VM reboot and second-host recovery",
    "RF offline release acceptance",
}
# Every report the dedicated host must supply, with the phase and file it comes from.
REPORTS = {
    "standard": ("original", "standard.json"),
    "sustained": ("original", "sustained.json"),
    "mature": ("original", "mature.json"),
    "combined": ("combined", "combined-1.json"),
    "combined_repeat": ("combined", "combined-2.json"),
    "long_duration": ("six-hour", "six-hour.json"),
}
# Results per phase, including the mature check and the two reconciliations of the combined phase.
PHASES = {"original": 4, "combined": 8, "six-hour": 1}
HOST_CHECKS = {
    "docker_cgroup_host",
    "enforced_host_profile",
    "ubuntu_cpu_time",
    "runtime_versions",
    "persistent_storage",
    "reviewed_inputs_and_lifetime",
    "source_image_identity",
    "kernel_runtime_enforcement",
}


def host_run(directory, phase):
    """Read one run directory of qualification_runner.py and verify every retained file."""
    files = {}
    for line in (directory / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        files[name] = digest
    present = {
        p.relative_to(directory).as_posix()
        for p in directory.rglob("*")
        if p.is_symlink() or not p.is_dir()
    } - {"SHA256SUMS"}
    if present != set(files):
        raise ValueError("Missing or unlisted host evidence file")
    for name, digest in files.items():
        path = directory / name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Altered host evidence file")
    reports = {
        key: json.loads((directory / name).read_text())
        for key, (owner, name) in REPORTS.items()
        if owner == phase
    }
    return reports, {
        "execution": json.loads((directory / "execution.json").read_text()),
        "preflight": json.loads((directory / "preflight.json").read_text()),
        "files": files,
    }


def require_host_runs(proof, commit, devices=1000):
    """Every performance report must come from a complete phase on a qualified host."""
    runs = proof["host_runs"]
    if set(runs) != set(PHASES):
        raise ValueError("All three dedicated-host phases required")
    images = {role: proof["standard"][role] for role in ("backend", "postgres")}
    trees = set()
    for phase, commands in PHASES.items():
        execution, preflight = runs[phase]["execution"], runs[phase]["preflight"]
        results = execution.get("results", [])
        if (
            execution.get("status") != "PASS"
            or execution.get("phase") != phase
            or execution.get("source_commit") != commit
            or execution.get("devices", 1000) != devices
            or len(results) != commands
            or any(row.get("return_code") != 0 for row in results)
        ):
            raise ValueError("Complete passed dedicated-host phase required: " + phase)
        trees.add(execution.get("source_tree"))
        checks = {row.get("check"): row for row in preflight.get("checks", [])}
        if (
            preflight.get("status") != "PASS"
            or preflight.get("phase") != phase
            or set(checks) != HOST_CHECKS
            or any(row.get("status") != "PASS" for row in checks.values())
        ):
            raise ValueError("Passed dedicated-host preflight required: " + phase)
        inputs = checks["reviewed_inputs_and_lifetime"]["evidence"]
        if inputs.get("source_commit") != commit or inputs.get("devices", 1000) != devices or any(
            inputs[role]["image_id"] != images[role] for role in images
        ):
            raise ValueError("Host inputs do not match the measured source and images")
    for mode in REPORTS:
        report = proof[mode]
        if report.get("source_commit") != commit or report.get("verified_backend_source") is not True:
            raise ValueError("Exact-source host report required: " + mode)
        if any(report[role] != images[role] for role in images):
            raise ValueError("Every host report must measure the same images")
        trees.add(report.get("source_tree"))
    if len(trees) != 1:
        raise ValueError("One exact source tree required for every host report")


def validate(proof, commit, devices=1000):
    """devices=500 is the separate capacity class of one host; it never proves 1,000."""
    if not isinstance(proof, dict) or set(proof) != {"workflows", "host_runs", *REPORTS}:
        raise ValueError("Two CI workflows and every dedicated-host report required")
    for mode in REPORTS:
        for role in ("backend", "postgres"):
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", str(proof[mode].get(role, ""))):
                raise ValueError("Immutable diagnostic image identities required")
    for mode, gate in (("standard", require_acceptance), ("sustained", require_soak)):
        if "support_load_limits" not in proof[mode]:
            raise ValueError("Original workload with concurrent support load required")
        gate(proof[mode], devices=devices)
    inputs = []
    for mode in ("combined", "combined_repeat"):
        combined = proof[mode]
        if combined.get("source_commit") != commit or combined.get("verified_backend_source") is not True:
            raise ValueError("Exact-source combined workload evidence required")
        require_combined(combined, devices=devices)
        inputs += [row.get("input_sha256") for row in combined.get("combined_execution_proofs") or []]
    if len(inputs) != 6 or len(set(inputs)) != 6 or None in inputs:
        raise ValueError("Two independent combined runs, 360 rounds in total, required")
    mature = proof["mature"]
    if (
        mature.get("source_commit") != commit
        or mature.get("verified_backend_source") is not True
        or mature.get("target_status") != "NOT TESTED"
        or not mature.get("mature_diagnostic")
    ):
        raise ValueError("Exact-source complete mature diagnostic required")
    require_mature(mature, devices=devices)
    longrun = proof["long_duration"]
    require_six_hour(longrun, devices=devices)
    if (
        longrun.get("source_commit") != commit
        or longrun.get("verified_backend_source") is not True
        or longrun.get("diagnostic_integrity") != "PASS"
        or longrun.get("target_status") != "NOT TESTED"
        or not longrun.get("extended_diagnostic")
    ):
        raise ValueError("Exact-source completed long-duration evidence required")
    expected_limits = {
        "backend_cpus": 2,
        "backend_memory_mib": 768,
        "database_cpus": 2,
        "database_memory_mib": 1024,
        "polling_threads": 8,
        "pool_size": 10,
    }
    if longrun.get("limits") != expected_limits or not {
        "fsync=on",
        "full_page_writes=on",
        "synchronous_commit=on",
    } <= set(longrun.get("postgres_settings", [])):
        raise ValueError("Original resource and durability settings required")
    filesystems = longrun.get("volume_filesystems", {})
    if filesystems != {"postgres": "ext4", "monitoring_outbox": "ext4"}:
        raise ValueError("Actual persistent ext4 required on both qualification volumes")
    validate_environment(longrun.get('execution_environment', {}))
    records = longrun.get("records", [])
    if len(records) != 1:
        raise ValueError("Complete six-hour record required")
    record = records[0]
    rounds = record.get("rounds", [])
    if (
        record.get("devices") != devices
        or record.get("sites") != 40
        or record.get("concurrency") != 8
    ):
        raise ValueError("Full monitoring workload required")
    if (
        record.get("wall_seconds", 0) < 21600
        or len(rounds) != 721
        or record.get("seed_samples_per_device") != 1000
        or record.get("samples_and_unique_receipts") != 721 * devices
    ):
        raise ValueError(
            "At least six actual monitoring hours and all samples required"
        )
    for n, row in enumerate(rounds, 1):
        state = row.get("stability", {})
        pool = row.get("runtime_diagnostics", {}).get("pool", {})
        if (
            row.get("round") != n
            or not 0 < row.get("elapsed_seconds", 0) <= 15
            or state.get("samples") != (1000 + n) * devices
            or state.get("receipts") != (1000 + n) * devices
            or any(
                state.get(k) != 0
                for k in [
                    "leased",
                    "due",
                    "outbox",
                    "incorrect_device_counts",
                    "duplicate_sample_slots",
                    "incorrect_receipt_devices",
                ]
            )
            or row.get("samples") != devices
            or row.get("phase_profile_inclusive", {})
            .get("durability.fsync", {})
            .get("calls")
            != 3 * devices
            or pool.get("checked_out") != 0
            or pool.get("checkouts") != pool.get("checkins")
        ):
            raise ValueError(
                "Long-duration performance/integrity remains unresolved; no rc.2"
            )
    require_host_runs(proof, commit, devices)
    proof = proof["workflows"]
    if not isinstance(proof, list) or len(proof) != 2:
        raise ValueError("Two independent workflow records required")
    events = set()
    ids = set()
    for record in proof:
        run = record["workflow"]
        jobs = record["jobs"]
        if (
            run["head_sha"] != commit
            or run["status"] != "completed"
            or run["conclusion"] != "success"
            or run["run_attempt"] != 1
            or run["path"] != ".github/workflows/ci.yml"
            or run["head_repository"]["full_name"] != REPOSITORY
        ):
            raise ValueError(
                "Exact-head first-attempt successful CI evidence required; preserve earlier failures"
            )
        if run["event"] not in {"push", "pull_request"}:
            raise ValueError("Independent push and PR required")
        if (
            len(jobs) != 13
            or {j["name"] for j in jobs} != JOBS
            or any(
                j["conclusion"] != "success"
                or j["status"] != "completed"
                or j["run_id"] != run["id"]
                for j in jobs
            )
        ):
            raise ValueError("All thirteen actual job conclusions required")
        events.add(run["event"])
        ids.add(run["id"])
    if events != {"push", "pull_request"} or len(ids) != 2:
        raise ValueError("Independent push and PR required")
    return True


def collect(ident):
    if type(ident) is not int or ident <= 0:
        raise ValueError("Numeric workflow identity required")

    def read(suffix):
        return json.loads(
            subprocess.check_output(
                [
                    "/usr/bin/gh",
                    "api",
                    f"repos/{REPOSITORY}/actions/runs/{ident}" + suffix,
                ],
                timeout=60,
            )
        )

    return {"workflow": read(""), "jobs": read("/jobs?per_page=100")["jobs"]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit", required=True)
    p.add_argument("--push-run", type=int, required=True)
    p.add_argument("--pr-run", type=int, required=True)
    for phase in PHASES:
        p.add_argument(f"--{phase}-run", type=Path, required=True, help="Unpacked run directory of this phase")
    p.add_argument("--devices", type=int, choices=(500, 1000), default=1000)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    proof = {"host_runs": {}}
    for phase in PHASES:
        reports, proof["host_runs"][phase] = host_run(getattr(a, phase.replace("-", "_") + "_run"), phase)
        proof.update(reports)
    proof["workflows"] = [collect(a.push_run), collect(a.pr_run)]
    validate(proof, a.commit, a.devices)
    with a.output.open("x") as f:
        json.dump(proof, f, indent=2)
        f.write("\n")
    print(
        f"Both exact-head workflows and all three host phases passed at {a.devices} devices; evidence recorded. "
        + ("1,000 devices remains NOT QUALIFIED. " if a.devices < 1000 else "")
        + "Production remains unauthorized."
    )
