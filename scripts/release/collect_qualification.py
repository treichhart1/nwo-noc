"""Authenticated, read-only final CI evidence collection. Never release approval."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from qualified_environment import validate as validate_environment
from pilot_benchmark import require_combined,require_six_hour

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


def validate(proof, commit):
    if not isinstance(proof, dict) or set(proof) != {
        "workflows",
        "long_duration",
        "mature",
        "combined",
    }:
        raise ValueError("Two CI workflows, combined workload and completed six-hour diagnostic required")
    for mode in ("long_duration", "mature", "combined"):
        for role in ("backend", "postgres"):
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", str(proof[mode].get(role, ""))):
                raise ValueError("Immutable diagnostic image identities required")
    combined=proof["combined"]
    if combined.get("source_commit")!=commit or combined.get("verified_backend_source") is not True:
        raise ValueError("Exact-source combined workload evidence required")
    require_combined(combined)
    mature = proof["mature"]
    if (
        mature.get("source_commit") != commit
        or mature.get("verified_backend_source") is not True
        or mature.get("target_status") != "NOT TESTED"
        or not mature.get("mature_diagnostic")
    ):
        raise ValueError("Exact-source complete mature diagnostic required")
    profiles = mature.get("records", [])
    if [r.get("seed_samples_per_device") for r in profiles] != [0, 60, 100, 1000, 2000]:
        raise ValueError("Every mature dataset profile required")
    for profile in profiles:
        depth = profile["seed_samples_per_device"]
        rows = profile.get("rounds", [])
        if (
            len(rows) != 6
            or profile.get("devices") != 1000
            or profile.get("sites") != 40
        ):
            raise ValueError("Complete mature workload required")
        for n, row in enumerate(rows, 1):
            state = row.get("stability", {})
            if (
                row.get("round") != n
                or not 0 < row.get("elapsed_seconds", 0) <= 15
                or row.get("samples") != 1000
                or state.get("samples") != (depth + n) * 1000
                or state.get("receipts") != (depth + n) * 1000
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
            ):
                raise ValueError(
                    "Mature performance/integrity remains unresolved; no rc.2"
                )
    longrun = proof["long_duration"]
    require_six_hour(longrun)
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
        record.get("devices") != 1000
        or record.get("sites") != 40
        or record.get("concurrency") != 8
    ):
        raise ValueError("Full monitoring workload required")
    if (
        record.get("wall_seconds", 0) < 21600
        or len(rounds) != 721
        or record.get("seed_samples_per_device") != 1000
        or record.get("samples_and_unique_receipts") != 721000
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
            or state.get("samples") != 1000000 + n * 1000
            or state.get("receipts") != 1000000 + n * 1000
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
            or row.get("samples") != 1000
            or row.get("phase_profile_inclusive", {})
            .get("durability.fsync", {})
            .get("calls")
            != 3000
            or pool.get("checked_out") != 0
            or pool.get("checkouts") != pool.get("checkins")
        ):
            raise ValueError(
                "Long-duration performance/integrity remains unresolved; no rc.2"
            )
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
    p.add_argument("--long-report", type=Path, required=True)
    p.add_argument("--mature-report", type=Path, required=True)
    p.add_argument("--combined-report", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    proof = {
        "workflows": [collect(a.push_run), collect(a.pr_run)],
        "long_duration": json.loads(a.long_report.read_text()),
        "mature": json.loads(a.mature_report.read_text()),
        "combined": json.loads(a.combined_report.read_text()),
    }
    validate(proof, a.commit)
    with a.output.open("x") as f:
        json.dump(proof, f, indent=2)
        f.write("\n")
    print(
        "Both exact-head workflows passed; evidence recorded. Production remains unauthorized."
    )
