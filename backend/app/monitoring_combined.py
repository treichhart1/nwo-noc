"""Full combined acceptance workload; API activity shares the poller cgroup."""
import argparse
import json


def __getattr__(name):
    # Preserve the existing component-test import without loading the web stack
    # into the production-shaped monitoring process.
    if name == 'Companion':
        from app.monitoring_companion import Companion
        return Companion
    raise AttributeError(name)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--customers',type=int,choices=(500,1000,2500))
    parser.add_argument('--six-round-diagnostic',action='store_true')
    from app.monitoring_benchmark import device_argument, measure
    device_argument(parser)
    args=parser.parse_args()
    from app.monitoring_isolation import IsolatedCompanion
    for count in ((args.customers,) if args.customers else (500,1000,2500)):
        print(json.dumps(measure(args.devices,sustained=not args.six_round_diagnostic,mature_history=1000,combined_observer=IsolatedCompanion(count))),flush=True)


if __name__ == '__main__':main()
