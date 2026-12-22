"""Predetermined A-B-C-D-D-C-B-A PG16 experiments; no production tuning.

All trials use fresh durable volumes, identical source/images/history/workload,
and original enforced quotas. Six diagnostic rounds never replace acceptance.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
from datetime import datetime,timezone,timedelta
from pilot_benchmark import measure, require_durable_profile, STORAGE_PROFILES
from qualified_environment import validate

ORDER=('A','B','C','D','D','C','B','A')


def require_storage(report):
    if not report.get('storage_diagnostic') or report.get('storage_profile') not in STORAGE_PROFILES:
        raise ValueError('Explicit storage diagnostic required')
    if report.get('storage_observation_errors'):
        raise ValueError('Storage observations incomplete; all available evidence retained')
    require_durable_profile(report,allow_storage_diagnostic=True)
    validate(report.get('execution_environment',{}))
    if not report.get('verified_backend_source') or not report.get('source_commit') or not report.get('source_tree'):
        raise ValueError('Exact reviewed application source required')
    records=report.get('records',[])
    if len(records)!=1:
        raise ValueError('One complete mature storage diagnostic required')
    row=records[0];customers=report.get('storage_combined_customers');count=60 if customers else 6
    if customers is not None:
        from pilot_benchmark import require_isolation
        companion=row.get('combined_workload',{});require_isolation(companion)
        if customers not in (500,1000,2500) or companion.get('customer_mappings')!=customers or companion.get('errors') or companion.get('fixture_http_requests',0)<20 or len(companion.get('cycles',[]))<100:
            raise ValueError('Complete bounded combined workload required')
        if (companion.get('pool_checked_out_at_stop')!=0 or companion.get('database_pool_size')!=1
            or companion.get('worker_threads')!=1 or companion.get('dashboard_http_concurrency')!=1
            or not companion.get('same_backend_resource_limit') or companion.get('successful_authentications',0)<2):
            raise ValueError('Original bounded companion and connection limits required')
        if row.get('sustained') is not True or row.get('wall_seconds',0)<1770 or row.get('scheduled_interval_seconds')!=30:
            raise ValueError('All60real-clock combined rounds required')
        for cycle in companion['cycles']:
            summary=cycle['summary']
            if summary['active_services']!=customers or summary['active_customers']!=customers or not summary.get('counts_reconciled') or cycle['canonical_tickets']!=1:
                raise ValueError('Combined customer/ticket reconciliation failed')
    if (row.get('devices'),row.get('sites'),row.get('concurrency'),row.get('seed_samples_per_device'),row.get('samples_and_unique_receipts'))!=(1000,40,8,1000,count*1000) or len(row.get('rounds',[]))!=count:
        raise ValueError('Original mature1000-device/40POP/8thread workload required')
    for n,r in enumerate(row['rounds'],1):
        state=r['stability'];pool=r['runtime_diagnostics']['pool']
        if (r['round']!=n or r['samples']!=1000 or not math.isfinite(r['elapsed_seconds']) or r['elapsed_seconds']<=0
            or state['samples']!=state['receipts'] or state['samples']!=(1000+n)*1000
            or any(state[k] for k in ('leased','due','outbox','incorrect_device_counts','duplicate_sample_slots','incorrect_receipt_devices'))
            or pool['checked_out'] or pool['checkouts']!=pool['checkins']
            or r['phase_profile_inclusive']['durability.fsync']['calls']!=3000):
            raise ValueError('Storage experiment lost workload, integrity or durability')
    events=row.get('storage_transaction_events',{})
    if events.get('overflow') or len(events.get('events',[]))<count*4000:
        raise ValueError('Complete transaction and filesystem timing evidence required')
    allowed={'operation','started_at','completed_at','monotonic_ns','duration_ns','thread','outcome'}
    for event in events['events']:
        if set(event)!=allowed or event['operation'] not in {'filesystem.fsync','transaction.commit'} or event['duration_ns']<0:
            raise ValueError('Invalid or unsafe transaction trace')
    observer=report.get('storage_observations',{})
    if observer.get('errors') or len(observer.get('samples',[]))<2:
        raise ValueError('PG storage observations incomplete; evidence retained')
    expected=STORAGE_PROFILES[report['storage_profile']]
    for sample in observer['samples']:
        value=sample['postgres'];settings=value['settings']
        if (not 160000<=value['version']<170000 or not sample['postgres_container'].get('available')
            or not value.get('io') or not {'wal_bytes','wal_sync','wal_write','wal_sync_time','wal_write_time'}<=set(value.get('wal',{}))):
            raise ValueError('Actual PG16 cgroup observations required')
        if (settings['shared_buffers']!=str(32768 if expected['shared_buffers']=='256MB' else 16384)
            or settings['commit_delay']!=expected['commit_delay'] or settings['commit_siblings']!='5'
            or settings['wal_buffers']!='512' or settings['block_size']!='8192'
            or any(settings[k]!='on' for k in ('track_io_timing','track_wal_io_timing','fsync','full_page_writes','synchronous_commit'))):
            raise ValueError('Observed PostgreSQL settings differ from predetermined experiment')
    return True


def compare(reports):
    if tuple(r.get('storage_profile') for r in reports)!=ORDER:
        raise ValueError('All eight predetermined trials required, including failures')
    for r in reports:require_storage(r)
    if any(r.get('storage_combined_customers')!=reports[0].get('storage_combined_customers') for r in reports):
        raise ValueError('Combined workload differs between controls')
    for key in ('backend','postgres','source_commit','source_tree','controller_boot_id_sha256','limits','volume_filesystems','storage_fixture_sha256'):
        if not reports[0].get(key) or any(r.get(key)!=reports[0][key] for r in reports):
            raise ValueError('Unmatched experiment identity: '+key)
    models={x['runtime_diagnostics']['cpu']['model'] for r in reports for x in r['records'][0]['rounds']}
    if len(models)!=1:raise ValueError('One hardware model and controller boot required')
    configurations=[{k:v for k,v in r['storage_observations']['samples'][0]['postgres']['settings'].items()
                     if k not in ('shared_buffers','commit_delay')} for r in reports]
    if any(c!=configurations[0] for c in configurations):
        raise ValueError('Other PostgreSQL settings changed between experiments')
    result={}
    for name in 'ABCD':
        rounds=[x for report in reports if report['storage_profile']==name for x in report['records'][0]['rounds']]
        times=[x['elapsed_seconds'] for x in rounds]
        result[name]={'all_measured_rounds_seconds':times,'minimum':min(times),'mean':statistics.mean(times),
            'median':statistics.median(times),'maximum':max(times),'above15s':sum(t>15 for t in times),
            'mean_process_cpu_seconds':statistics.mean(x['resources']['cpu_seconds'] for x in rounds)}
    baseline=result['A']
    for name in 'BCD':
        row=result[name];row['mean_improvement_fraction']=1-row['mean']/baseline['mean']
        row['median_improvement_fraction']=1-row['median']/baseline['median']
        row['meets_predeclared_diagnostic_criterion']=(row['mean_improvement_fraction']>=.05
            and row['median_improvement_fraction']>=.05 and row['above15s']==0 and row['maximum']<=baseline['maximum'])
    eligible=[n for n in 'BC' if result[n]['meets_predeclared_diagnostic_criterion']]
    best=min(eligible,key=lambda n:result[n]['mean']) if eligible else None
    if result['D']['meets_predeclared_diagnostic_criterion'] and (best is None or result['D']['mean']<=.98*result[best]['mean']):
        best='D'
    from storage_analysis import summarize_trial
    return {'scope':'Bounded matched diagnostic, NOT original/combined/six-hour acceptance or production configuration approval',
            'order':ORDER,'profiles':result,'candidate_for_further_review':best,
            'storage_intervals':[{'trial':n+1,'profile':r['storage_profile'],**summarize_trial(r)} for n,r in enumerate(reports)],
            'decision':'NO OPTIMIZATION ACCEPTED' if best is None else 'REQUIRES CRASH/RESTORE AND COMPLETE QUALIFICATION',
            'production_authorized':False,'history_truncated':False,'all_failures_retained':True}


def run(args):
    commands=[{'trial':i+1,'profile':p,'settings':STORAGE_PROFILES[p]} for i,p in enumerate(ORDER)]
    protocol={'order':commands,'mode':'full combined60real-clock rounds' if args.combined_customers else 'monitor-only6round diagnostic',
              'customer_profile':args.combined_customers,'rounds_per_trial':60 if args.combined_customers else 6,
              'retained_history_per_device':1000,'minimum_lease_hours':20 if args.combined_customers else 9}
    if not args.execute:
        print(json.dumps({'status':'PLAN ONLY',**protocol,'host_changes':False,'qualification':False},indent=2));return
    if not args.inputs:
        raise ValueError('Existing reviewed qualification inputs required')
    from qualification_preflight import inputs
    data=inputs(args.inputs,phase='storage-controls' if args.combined_customers else 'matched')
    expiry=datetime.fromisoformat(data['lease_expires_at'].replace('Z','+00:00'))
    if expiry-datetime.now(timezone.utc)<timedelta(hours=protocol['minimum_lease_hours']):
        raise ValueError('Complete predetermined protocol reservation required before any storage trial')
    if args.combined_customers is not None and data['customer_profile']!=args.combined_customers:
        raise ValueError('Combined capacity differs from independently reviewed inputs')
    from qualified_environment import read_host,require_host
    require_host(read_host())
    from pilot_benchmark import command
    identities=[command(['docker','image','inspect','--format','{{.Id}}',x]).stdout.strip() for x in (args.backend,args.postgres)]
    if identities!=[data['backend']['image_id'],data['postgres']['image_id']]:
        raise ValueError('Images differ from reviewed exact-source/scanned inputs')
    import subprocess
    source=lambda name:subprocess.check_output(['git','rev-parse',name],text=True,timeout=10).strip()
    def clean():
        if subprocess.check_output(['git','status','--porcelain'],text=True,timeout=10).strip():
            raise ValueError('Clean immutable reviewed checkout required for storage comparisons')
    clean()
    if source('HEAD')!=data['source_commit'] or source('HEAD^{tree}')!=data['source_tree']:
        raise ValueError('Reviewed source commit/tree mismatch')
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.output/'PROTOCOL.json').write_text(json.dumps({**protocol,'authorization_reference':data['authorization_reference'],
        'reviewed_inputs_sha256':hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
        'criterion':'At least5% improvement in mean AND median across both trials, zero>15s, max no worse than baseline. D also>=2% mean gain beyond best eligible individual. No production approval.'},indent=2)+'\n')
    reports=[]
    try:
        from qualification_preflight import preflight
        environment=preflight(args.inputs,args.output,'storage-controls' if args.combined_customers else 'matched',probe=True)
        (args.output/'PREFLIGHT.json').write_text(json.dumps(environment,indent=2)+'\n')
        if environment['status']!='PASS':
            raise ValueError('Qualified storage executor preflight BLOCKED; no trial started; exact remediation retained')
        from storage_smoke import smoke
        smoke(*identities,args.output/'SMOKE.json')
        for trial in commands:
            clean()
            expires=datetime.fromisoformat(data['lease_expires_at'].replace('Z','+00:00'))
            if expires-datetime.now(timezone.utc)<timedelta(minutes=125 if args.combined_customers else 65):
                raise ValueError('Insufficient reserved time for a bounded trial and evidence; partial results retained')
            report=measure(*identities,args.output/('trial-'+str(trial['trial'])+'-'+trial['profile']+'.json'),storage_profile=trial['profile'],storage_customers=args.combined_customers)
            require_storage(report)
            reports.append(report)
        result=compare(reports)
        (args.output/'comparison.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
    finally:
        files=sorted(p for p in args.output.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
        (args.output/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(args.output).as_posix()+'\n' for p in files))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',required=True);p.add_argument('--postgres',required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--inputs',type=Path)
    p.add_argument('--combined-customers',type=int,choices=(500,1000,2500),help='Full60-round combined controls;requires20hlease onisolatedexecutor')
    p.add_argument('--execute',action='store_true')
    run(p.parse_args())
