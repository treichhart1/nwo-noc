"""Retained-history diagnostics; all seed data and real polling receipts preserved."""

import json
from app.monitoring_benchmark import measure

if __name__ == "__main__":
    for depth in (0, 60, 100, 1000, 2000):
        print(json.dumps(measure(1000, mature_history=depth)), flush=True)
