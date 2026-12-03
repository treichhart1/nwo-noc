"""Thirty-minute real-clock sustained test of the existing durable scheduler."""
import json
from app.monitoring_benchmark import measure

if __name__ == "__main__":
    print(json.dumps(measure(1000, sustained=True)), flush=True)
