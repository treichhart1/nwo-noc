"""Retained-history diagnostics; all seed data and real polling receipts preserved."""

import argparse
import json
import os
import select
import sys
from app.monitoring_benchmark import device_argument, measure


def gate(phase, depth):
    print(json.dumps({"mature_support_phase": phase, "depth": depth}), flush=True)
    if (
        not select.select([sys.stdin], [], [], 90)[0]
        or sys.stdin.readline() != "CONTINUE\n"
    ):
        raise RuntimeError("Mature support controller acknowledgement missing")


if __name__ == "__main__":
    arguments = argparse.ArgumentParser()
    device_argument(arguments)
    devices = arguments.parse_args().devices
    for depth in (0, 60, 100, 1000, 2000):
        coordinated = os.environ.get("NOC_MATURE_SUPPORT_COORDINATION") == "1"
        hook = (lambda: gate("ready", depth)) if coordinated else None
        print(
            json.dumps(measure(devices, mature_history=depth, before_measurement=hook)),
            flush=True,
        )
        if coordinated:
            gate("complete", depth)
