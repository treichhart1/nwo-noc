"""Thirty-minute real-clock sustained test of the existing durable scheduler."""
import argparse
import json
from app.monitoring_benchmark import device_argument, measure

if __name__ == "__main__":
    arguments = argparse.ArgumentParser()
    device_argument(arguments)
    print(json.dumps(measure(arguments.parse_args().devices, sustained=True)), flush=True)
