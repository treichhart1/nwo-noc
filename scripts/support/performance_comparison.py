"""Paired retained-history evidence. Never upgrades diagnostics to acceptance."""

import argparse
import json
import statistics
from pathlib import Path


def compare(control, support):
    for key in [
        "backend",
        "postgres",
        "limits",
        "volume_filesystems",
        "postgres_settings",
        "source_commit",
        "source_tree",
        "backend_source_sha256",
    ]:
        if key not in control or control[key] != support.get(key):
            raise ValueError(
                "Unmatched source/image/resource/durability profile: " + key
            )
    if (
        not control.get("mature_diagnostic")
        or not support.get("mature_diagnostic")
        or control.get("support_load_limits")
        or not support.get("support_load_limits")
    ):
        raise ValueError("Explicit disabled/enabled mature pair required")
    if support.get("support_load", {}).get("status") != "PASS":
        raise ValueError("Support load integrity did not pass")
    windows = support.get("support_load_profiles", [])
    if [x.get("depth") for x in windows] != [0, 60, 100, 1000, 2000]:
        raise ValueError(
            "All five independently authenticated measurement windows required"
        )
    for window in windows:
        r = window.get("result", {})
        if (
            r.get("status") != "PASS"
            or not r.get("verified_workload_required")
            or r.get("inbound_outcomes") != {"message_retained": r.get("requests")}
            or not r.get("requests")
        ):
            raise ValueError(
                "Expired or suppressed support is not a qualified measured workload"
            )
    c = {r["seed_samples_per_device"]: r for r in control["records"]}
    s = {r["seed_samples_per_device"]: r for r in support["records"]}
    if set(c) != set(s) or set(c) != {0, 60, 100, 1000, 2000}:
        raise ValueError("All retained-history depths required")
    profiles = []
    for depth in c:
        result = {"seed_samples_per_device": depth}
        for name, source in [
            ("support_disabled", c[depth]),
            ("support_enabled", s[depth]),
        ]:
            rounds = source["rounds"]
            times = [r["elapsed_seconds"] for r in rounds]
            if (
                len(rounds) != 6
                or source["samples_and_unique_receipts"] != 6000
                or source["total_retained_samples_and_receipts"] != depth * 1000 + 6000
            ):
                raise ValueError("Missing samples, receipts or rounds")
            result[name] = {
                "minimum_seconds": min(times),
                "median_seconds": statistics.median(times),
                "maximum_seconds": max(times),
                "rounds_over_15_seconds": sum(t > 15 for t in times),
                "all_rounds": rounds,
                "samples_and_unique_receipts": source["samples_and_unique_receipts"],
                "total_retained_samples_and_receipts": source[
                    "total_retained_samples_and_receipts"
                ],
                "health_query_ms": source.get("health_query_ms"),
                "query_plans": source.get("query_plans_after_all_measurements"),
            }
        result["median_delta_seconds"] = (
            result["support_enabled"]["median_seconds"]
            - result["support_disabled"]["median_seconds"]
        )
        profiles.append(result)
    return {
        "decision": "NO-GO",
        "qualification": "NOT TESTED",
        "scope": "Sequential matched source/image/resource/seed diagnostics on one runner; not randomized causal attribution or qualified six-hour acceptance. Every round and CPU, GC, SQL, fsync and resource profile retained.",
        "source_commit": control["source_commit"],
        "backend": control["backend"],
        "postgres": control["postgres"],
        "limits": control["limits"],
        "support_limits": support["support_load_limits"],
        "support_result": support["support_load"],
        "support_windows": windows,
        "control_database_observations": control.get("database_observations"),
        "support_database_observations": support.get("database_observations"),
        "profiles": profiles,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ["control", "support", "output"]:
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    result = compare(
        json.loads(args.control.read_text()), json.loads(args.support.read_text())
    )
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                "decision": result["decision"],
                "profiles": [
                    {
                        k: v
                        for k, v in r.items()
                        if k not in {"support_disabled", "support_enabled"}
                    }
                    for r in result["profiles"]
                ],
            }
        )
    )
