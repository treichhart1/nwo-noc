"""Combine independent exact-image profiles; no threshold/resource weakening."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import statistics
from pilot_benchmark import require_combined


def combine(paths):
    reports=[]
    for path in paths:
        raw=Path(path).read_bytes();report=json.loads(raw)
        count=report.get('combined_single_profile')
        if count not in (500,1000,2500):raise ValueError('Explicit independent capacity profile required')
        require_combined(report,profile=count,devices=report.get('target_devices',1000))
        if report.get('verified_backend_source') is not True:raise ValueError('Verified exact source required')
        reports.append((count,report,hashlib.sha256(raw).hexdigest()))
    reports.sort(key=lambda x:x[0])
    if [r[0] for r in reports]!=[500,1000,2500]:raise ValueError('All three unique customer capacities required')
    first=reports[0][1]
    for _,report,_ in reports[1:]:
        for field in ['backend','postgres','source_commit','source_tree','limits','postgres_settings','volume_filesystems','target_devices']:
            if report.get(field)!=first.get(field):raise ValueError('Mixed image, source or workload evidence: '+field)
    result=copy.deepcopy(first);result.pop('combined_single_profile')
    result['records']=[r for _,report,_ in reports for r in report['records']]
    result['combined_execution_proofs']=[{'customer_mappings':count,'execution_environment':report['execution_environment'],'input_sha256':digest} for count,report,digest in reports]
    values=[r['elapsed_seconds'] for record in result['records'] for r in record['rounds']]
    result.update(scope='Three independently executed shared-schema combined capacity profiles; exact same scanned image identities and source; not original or six-hour acceptance',measured_rounds=len(values),min_seconds=min(values),median_seconds=statistics.median(values),max_seconds=max(values))
    require_combined(result,devices=result.get('target_devices',1000))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--profiles',nargs=3,type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=combine(args.profiles)
    with args.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({'status':'PASS','scope':'combined only; six-hour qualification still independently required','measured_rounds':result['measured_rounds'],'maximum_seconds':result['max_seconds']}))
