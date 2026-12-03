"""Differential alert checks against the frozen, previously accepted rules.

The oracle is only the pure rules function from the exact reviewed baseline;
it cannot perform I/O or replace production monitoring.
"""

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
from statistics import median
import subprocess

import pytest

from app.services.monitoring_alerts import rules
from app.services.monitoring_policy import ReliabilityPolicy


@pytest.fixture(scope="module")
def baseline_rules():
    root = Path(__file__).resolve().parents[2]
    source = subprocess.check_output(
        ["git", "show", "b989c39dc634adf45ff6cbd1bf1ea6fba78a85f5:backend/app/services/monitoring_alerts.py"],
        cwd=root, text=True, timeout=10,
    )
    function = next(
        node for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == "rules"
    )
    namespace = {"median": median}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "accepted_rules", "exec"), namespace)
    return namespace["rules"]


@pytest.mark.parametrize("seed", range(100))
def test_stale_history_preserves_every_rule_result(baseline_rules, seed):
    rng = random.Random(seed)
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    policy = ReliabilityPolicy(stale_seconds=rng.choice([15, 60, 900]),
                               max_gap_seconds=rng.choice([15, 60, 900]))
    at = now - timedelta(seconds=4000)
    points = []
    uptime = 0
    context = 0
    for _ in range(rng.randrange(1, 101)):
        at += timedelta(seconds=rng.choice([0, 15, 30, 100, 1000]))
        uptime = 0 if rng.random() < .1 else uptime + 30
        context += int(rng.random() < .1)
        metrics = {key: rng.choice(values) for key, values in {
            "signal": [None, -90, -74, -60], "snr": [None, 10, 21, 30],
            "capacity": [None, 50, 110, 200], "temperature": [None, 50, 78, 90],
            "utilization": [None, 60, 80, 95], "noise": [None, -100, -90, -80],
            "modulation": [None, 1, 4, 8], "uptime": [None, uptime],
        }.items()}
        points.append({"at": at, "context": context, "metrics": metrics,
                       "radio_status": rng.choice([None, "up", "down"]),
                       "ethernet_status": rng.choice([None, "up", "down"])})
        # Check every prefix, including all-stale and future-only terminal data.
        assert rules(points, now, policy) == baseline_rules(points, now, policy)
