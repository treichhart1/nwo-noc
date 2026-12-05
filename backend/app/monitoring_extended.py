"""Separate sixty-minute diagnostic beyond the100-sample recent-history window.

Never a replacement for18 standard or60 sustained acceptance rounds.
"""
import json
from app.monitoring_benchmark import measure

if __name__ == "__main__":
    print(json.dumps(measure(1000, sustained=True, diagnostic_rounds=120)), flush=True)
