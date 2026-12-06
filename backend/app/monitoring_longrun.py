"""Separate six-hour721-round real-clock diagnostic on1000 retained samples/device.

Requires an isolated persistent-storage controller permitting more than six hours.
Never substitutes for the18+60 original acceptance gates.
"""

import json
from app.monitoring_benchmark import measure

if __name__ == "__main__":
    print(
        json.dumps(
            measure(1000, sustained=True, diagnostic_rounds=721, mature_history=1000)
        ),
        flush=True,
    )
