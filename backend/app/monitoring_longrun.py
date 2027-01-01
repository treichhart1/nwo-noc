"""721 real-clock rounds; a separate qualified executor is mandatory."""
import argparse
import json
from app.monitoring_benchmark import device_argument, measure

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--customers',type=int,choices=(500,1000,2500));device_argument(p);a=p.parse_args()
    observer=None
    if a.customers:
        from app.monitoring_isolation import IsolatedCompanion
        observer=IsolatedCompanion(a.customers)
    print(json.dumps(measure(a.devices,sustained=True,diagnostic_rounds=721,mature_history=1000,combined_observer=observer)),flush=True)
