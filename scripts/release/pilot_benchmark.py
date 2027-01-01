"""Repeated synthetic polling with explicit container CPU/RAM limits and no internet."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import uuid
import math
import hashlib

# Experimental only. Never applied to original or combined acceptance defaults.
STORAGE_PROFILES = {
    'A': {'shared_buffers':'128MB','commit_delay':'0'},
    'B': {'shared_buffers':'256MB','commit_delay':'0'},
    'C': {'shared_buffers':'128MB','commit_delay':'250'},
    'D': {'shared_buffers':'256MB','commit_delay':'250'},
}


def command(args, *, check=True, timeout=1200):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError('Isolated benchmark command failed: ' + args[0])
    return result


def database_evidence(database):
    """Read-only PG16 counters. Never enable timing or change durability for a test."""
    query = """SELECT json_build_object(
        'wal', (SELECT row_to_json(w) FROM (SELECT wal_records,wal_fpi,wal_bytes,
            wal_buffers_full,wal_write,wal_sync,wal_write_time,wal_sync_time,stats_reset
            FROM pg_stat_wal) w),
        'database', (SELECT row_to_json(d) FROM (SELECT xact_commit,xact_rollback,
            blks_read,blks_hit,temp_bytes,deadlocks,blk_read_time,blk_write_time,stats_reset
            FROM pg_stat_database WHERE datname=current_database()) d),
        'track_io_timing', current_setting('track_io_timing'),
        'track_wal_io_timing', current_setting('track_wal_io_timing'))"""
    value = json.loads(command(['docker','exec',database,'psql','-U','synthetic',
                               '-d','nwo_noc','-A','-t','-c',query]).stdout)
    # Zero timings while tracking is disabled mean unavailable, not no I/O wait.
    if value['track_wal_io_timing'] != 'on':
        value['wal']['wal_write_time'] = value['wal']['wal_sync_time'] = None
    if value['track_io_timing'] != 'on':
        value['database']['blk_read_time'] = value['database']['blk_write_time'] = None
    return value


def verified_longrun_source(backend, *, full_clean=True):
    root=Path(__file__).resolve().parents[2]
    def git(*args):return subprocess.check_output(['/usr/bin/git','-c',f'safe.directory={root}','-C',str(root),*args],text=True,timeout=30).strip()
    if full_clean and git('status','--porcelain','--untracked-files=all'):raise ValueError('Clean exact source required for six-hour evidence')
    if git('diff','--name-only','HEAD','--','backend/app','backend/requirements.lock') or git('ls-files','--others','--exclude-standard','backend/app'):raise ValueError('Exact committed backend source required')
    expected={}
    for name in git('ls-files','backend/app','backend/requirements.lock').splitlines():
        if name.endswith('.py') or name=='backend/requirements.lock':
            expected[name.removeprefix('backend/')]=hashlib.sha256((root/name).read_bytes()).hexdigest()
    code="from pathlib import Path; import json,hashlib; r=Path('/app'); p=list((r/'app').rglob('*.py'))+[r/'requirements.lock']; print(json.dumps({f.relative_to(r).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in p}))"
    actual=json.loads(command(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python',backend,'-c',code]).stdout)
    if actual!=expected:raise ValueError('Six-hour image does not contain the exact reviewed backend source')
    return {'source_commit':git('rev-parse','HEAD'),'source_tree':git('rev-parse','HEAD^{tree}'),
            'verified_backend_source':True,'backend_source_sha256':actual}


def start_support(database, backend, network, prefix, depth=None):
    if depth is not None and depth not in (0,60,100,1000,2000):raise ValueError('Unsupported support experiment')
    suffix='' if depth is None else '_'+str(depth)
    name=prefix+'-support'+suffix
    dbname='noc_support_load'+suffix
    command(['docker','exec',database,'psql','-U','synthetic','-d','nwo_noc','-c','CREATE DATABASE '+dbname])
    try:
        command(['docker','run','-d','--name',name,'--network',network,'--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--cpus','0.25','--memory','256m','--pids-limit','64','--tmpfs','/tmp:rw,noexec,nosuid,size=16m',
            '-e','DATABASE_URL=postgresql+psycopg://synthetic:synthetic-ci-only@db:5432/'+dbname,
            '-e','SECRET_KEY=synthetic-support-load-only-key','-e','ADMIN_PASSWORD=synthetic-fixture-only',
            '-e','APP_ENV=staging','-e','OFFLINE_MODE=true','-e','SYNTHETIC_MONITORING_ENABLED=true','-e','CUSTOMER_SUPPORT_DELIVERY_FIXTURE=true',
            *(['-e','NOC_SUPPORT_LOAD_REQUIRE_VERIFIED=1'] if depth is not None else []),
            '--entrypoint','python',backend,'-m','app.customer_support.load_fixture'])
        import time
        for _ in range(90):
            logs=command(['docker','logs',name],check=False).stdout
            if any(json.loads(line).get('support_load_ready') for line in logs.splitlines() if line.startswith('{')):return name
            if command(['docker','inspect','--format','{{.State.Running}}',name],check=False).stdout.strip()!='true':break
            time.sleep(1)
        raise RuntimeError('Isolated support readiness failed')
    except Exception:
        command(['docker','rm','-f',name],check=False)
        raise


def finish_support(name):
    command(['docker','stop','--time','20',name],check=False)
    logs=command(['docker','logs',name],check=False).stdout
    complete=[json.loads(line) for line in logs.splitlines() if line.startswith('{') and json.loads(line).get('support_load_complete')]
    command(['docker','rm',name],check=False)
    return complete[-1] if complete else {'status':'FAIL','reason':'No complete support evidence; process interruption or startup failure'}


def summarize_support_windows(windows):
    rows=[x['result'] for x in windows]
    valid=[x['depth'] for x in windows]==[0,60,100,1000,2000]
    for row in rows:
        valid=valid and row.get('status')=='PASS' and row.get('verified_workload_required') and row.get('inbound_outcomes')=={'message_retained':row.get('requests')}
    return {'status':'PASS' if valid else 'FAIL','support_load_complete':bool(valid),
            'requests':sum(x.get('requests',0) for x in rows),
            'inbound_records':sum(x.get('inbound_records',0) for x in rows),
            'attempts':sum(x.get('attempts',0) for x in rows),
            'errors':sum(x.get('errors',0) for x in rows),
            'maximum_rss_kib':max((x.get('maximum_rss_kib',0) for x in rows),default=0),
            'scope':'Five independent original20-peer/200-per-hour fixtures, active only during the six timed rounds AFTER each retained-history seed. No long-lived verification or rate-limit bypass. Every support DB retained until final disposable cleanup.'}


def measure(backend, postgres, output, *, soak=False, stack_profile=False, extended=False, mature=False, longrun=False, verify_source=False, support_load=False, combined=False, combined_profile=None, matched_layout=None, longrun_customers=None, storage_profile=None, storage_customers=None, devices=1000):
    require_devices(devices)
    if devices!=1000 and (stack_profile or storage_profile or matched_layout or (extended and not longrun)):raise ValueError('Separate diagnostics keep the original 1000-device workload')
    if devices!=1000 and (longrun and longrun_customers is None or combined and combined_profile is None):raise ValueError('Explicit customer profile required')
    if storage_customers is not None and (storage_profile is None or type(storage_customers) is not int or storage_customers not in (500,1000,2500)):
        raise ValueError('Storage combined workload requires an explicit storage profile and approved synthetic capacity')
    if storage_profile is not None:
        if storage_profile not in STORAGE_PROFILES or any((soak,stack_profile,extended,mature,longrun,support_load,combined,combined_profile,matched_layout,longrun_customers)):
            raise ValueError('Separate fixed storage diagnostic required; not acceptance')
        mature=True;verify_source=True
    if matched_layout is not None:
        if matched_layout not in ('inline','process') or any((combined,soak,stack_profile,extended,mature,longrun,support_load,combined_profile)):raise ValueError('Separate matched diagnosis required')
        combined=True;combined_profile=500
    if longrun_customers is not None and (not longrun or longrun_customers not in (500,1000,2500)):raise ValueError('Explicit six-hour customer profile required')
    if combined_profile is not None and (not combined or combined_profile not in (500,1000,2500)):raise ValueError('Explicit combined profile required')
    if combined:
        if any((soak,stack_profile,extended,mature,longrun,support_load)):raise ValueError('Separate combined diagnostic required')
        mature=True;verify_source=True
    if support_load and (stack_profile or extended or longrun):raise ValueError('Support load is supported only for original acceptance or separately labelled mature paired diagnostics')
    support_owned=False
    support_name=None
    if mature and (soak or stack_profile or extended or longrun):
        raise ValueError('Mature diagnostics cannot replace acceptance')
    if longrun or combined or storage_profile:
        if longrun and (soak or stack_profile or mature or extended):raise ValueError('Separate six-hour diagnostic required')
        from qualified_environment import read_host, require_host
        qualified_host = read_host()
        require_host(qualified_host)
        if longrun:extended=True
    if extended:
        if soak or stack_profile:
            raise ValueError("Extended diagnostics cannot replace acceptance")
        soak = True
    expected_rounds = 60 if storage_customers else 120 if matched_layout else 60 if combined else 721 if longrun else 120 if extended else 60 if soak else 6
    output=Path(output)
    evidence_paths=[output,*[output.with_suffix(suffix) for suffix in
        ('.rounds.jsonl','.stderr.log','.attach.stdout.log','.attach.stderr.log','.attach.resources.jsonl','.attach.json')]]
    if any(path.exists() or path.is_symlink() for path in evidence_paths):
        raise ValueError('Fresh benchmark evidence prefix required; existing attempts retained')
    backend = command(['docker','image','inspect','--format','{{.Id}}',backend]).stdout.strip()
    postgres = command(['docker','image','inspect','--format','{{.Id}}',postgres]).stdout.strip()
    prefix = 'noc119-bench-' + uuid.uuid4().hex[:10]
    network, database = prefix + '-net', prefix + '-db'
    volume=prefix+'-data'
    spool_volume=prefix+'-spool'
    owned_network=owned_database=owned_volume=owned_spool=False
    storage_sampler=None
    fixture_stage=None
    records = []
    report = {'scope':'Synthetic2ms transport; no live equipment; process CPU/RSS exclude PostgreSQL',
              'backend':backend,'postgres':postgres,'host_cpus':os.cpu_count(),
              'host_memtotal':next(l.strip() for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemTotal:')),
              'limits':{'backend_cpus':2,'backend_memory_mib':768,'database_cpus':2,'database_memory_mib':1024,'polling_threads':8,'pool_size':10},
              'database_storage':'Disposable named Docker volume on CI host filesystem; physical medium unverified; not tmpfs',
              'monitoring_spool_storage':'Separate private named Docker volume; not tmpfs; every file/directory fsync preserved',
              'database_observations':[],
              'diagnostic_scope':'Additional read-only observations outside timed rounds; PG counters are cluster-wide/cumulative and may lag; disabled I/O timings are null',
              'controller_boot_id_sha256':__import__('hashlib').sha256(Path('/proc/sys/kernel/random/boot_id').read_bytes()).hexdigest(),
              'records':records,'target_devices':devices,'target_seconds':15,'target_status':'NOT TESTED'}
    if longrun or verify_source:report.update(verified_longrun_source(backend,full_clean=longrun))
    def controller_progress(phase, event):
        if not storage_profile:return
        from datetime import datetime,timezone
        import time
        row={'phase':phase,'event':event,'at':datetime.now(timezone.utc).isoformat(),'monotonic_ns':time.monotonic_ns()}
        report.setdefault('controller_progress',[]).append(row)
        print(json.dumps({'runner_controller_progress':row}),flush=True)
    try:
        if storage_profile:
            from runner_runtime import readable_fixture, check_readable
            fixture_stage=readable_fixture(Path(__file__).with_name('storage_polling_fixture.py'))
            fixture_files=fixture_stage.__enter__()
            # Runs as the image's default unprivileged UID before DB/volume initialization.
            report['fixture_preflight']=check_readable(backend,fixture_files,command)
        command(['docker','network','create','--internal',network])
        owned_network=True
        if command(['docker','volume','inspect',volume],check=False).returncode==0:raise RuntimeError('Existing volume retained; refusing benchmark')
        command(['docker','volume','create',volume]);owned_volume=True
        if command(['docker','volume','inspect',spool_volume],check=False).returncode==0:raise RuntimeError('Existing spool retained; refusing benchmark')
        command(['docker','volume','create',spool_volume]);owned_spool=True
        command(['docker','run','--rm','--network','none','--read-only','--user','0:0','--cap-drop','ALL','--cap-add','CHOWN',
                 '--mount',f'type=volume,src={spool_volume},dst=/volume','--entrypoint','python',backend,'-c',
                 "import os; os.chown('/volume',0,0); os.chmod('/volume',0o700); os.chown('/volume',10001,10001)"])
        for name in (volume,spool_volume):
            info=json.loads(command(['docker','volume','inspect',name]).stdout)[0]
            if info['Driver']!='local' or info.get('Options'):raise ValueError('Ordinary durable local volumes required')
        filesystems={}
        volume_devices={}
        for label,name in (('postgres',volume),('monitoring_outbox',spool_volume)):
            identity_code=("import os,json; d=os.stat('/volume').st_dev; print(json.dumps({'filesystem':fs[0],'device':str(os.major(d))+':'+str(os.minor(d))}))" if storage_profile else 'print(fs[0])')
            filesystem=command(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
                '--mount',f'type=volume,src={name},dst=/volume,readonly,volume-nocopy','--entrypoint','python',backend,'-c',
                "rows=[r.split() for r in open('/proc/mounts')]; fs=[r[2] for r in rows if r[1]=='/volume']; assert len(fs)==1 and fs[0] not in ('tmpfs','ramfs'); "+identity_code]).stdout.strip()
            if storage_profile:
                identity=json.loads(filesystem);volume_devices[label]=identity['device'];filesystem=identity['filesystem']
            filesystems[label]=filesystem
        report['volume_filesystems']=filesystems
        if storage_profile:report['volume_device_numbers']=volume_devices
        if (longrun or combined or storage_profile) and filesystems != {'postgres':'ext4','monitoring_outbox':'ext4'}:
            raise ValueError('Qualified diagnostic execution requires actual ext4 on both volumes')


        controller_progress('database_initialization','start')
        uid=command(['docker','run','--rm','--network','none','--entrypoint','id',postgres,'-u','postgres']).stdout.strip()
        command(['docker','run','--rm','--network','none','--read-only','--user','0:0','--cap-drop','ALL','--cap-add','CHOWN','--mount',f'type=volume,src={volume},dst=/var/lib/postgresql/data','--entrypoint','chown',postgres,uid+':'+uid,'/var/lib/postgresql/data'])
        command(['docker','run','-d','--name',database,'--network',network,'--network-alias','db','--user',uid+':'+uid,'--cap-drop','ALL','--security-opt','no-new-privileges',
                 '--cpus','2','--memory','1g','--mount',f'type=volume,src={volume},dst=/var/lib/postgresql/data',
                 '--tmpfs',f'/var/run/postgresql:rw,uid={uid},gid={uid},mode=700,size=16m',
                 '-e','POSTGRES_USER=synthetic','-e','POSTGRES_PASSWORD=synthetic-ci-only','-e','POSTGRES_DB=nwo_noc',postgres,
                 *(['postgres','-c','track_io_timing=on','-c','track_wal_io_timing=on',
                    '-c','wal_buffers=4MB','-c','commit_siblings=5',
                    '-c','shared_buffers='+STORAGE_PROFILES[storage_profile]['shared_buffers'],
                    '-c','commit_delay='+STORAGE_PROFILES[storage_profile]['commit_delay']]
                   if storage_profile else [])])
        owned_database=True
        import time
        for attempt in range(60):
            if command(['docker','exec',database,'pg_isready','-h','127.0.0.1','-U','synthetic','-d','nwo_noc'],check=False).returncode==0:break
            time.sleep(1)
        else: raise RuntimeError('Disposable PostgreSQL unavailable')
        controller_progress('database_initialization','complete')
        if support_load:
            report['support_load_limits']={'cpus':0.25,'memory_mib':256,'interval_seconds':10,'provider_concurrency':1,'ai_concurrency':1,'database_pool_size':1,'ai_budget_reservation_connections':1}
            if not mature:
                support_name=start_support(database,backend,network,prefix)
                support_owned=True
        report['postgres_settings']=command(['docker','exec',database,'psql','-U','synthetic','-d','nwo_noc','-A','-t','-c',"SELECT name||'='||setting FROM pg_settings WHERE name IN('fsync','synchronous_commit','shared_buffers','max_connections','full_page_writes') ORDER BY name"]).stdout.splitlines()
        if longrun or combined or storage_profile:
            from qualified_environment import inspect_container
            report['execution_environment']={'host':qualified_host,'containers':{'postgres':inspect_container(database)}}
        for repeat in (range(1,2) if soak or stack_profile or mature else range(1,4)):
            observation = {'repeat':repeat,'before':database_evidence(database)}
            report['database_observations'].append(observation)
            arguments=['docker','run','--rm',*(['--name',prefix+'-poller'] if soak or mature else []),'--network',network,'--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
                '--cpus','2','--memory','768m','--tmpfs','/tmp:rw,noexec,nosuid,size=128m',
                '--mount',f'type=volume,src={spool_volume},dst=/var/lib/nwo-noc/monitoring',
                '-e','NOC_BENCHMARK_SPOOL_ROOT=/var/lib/nwo-noc/monitoring',
                '-e','SECRET_KEY=noc119-synthetic-secret-key-noc119-synthetic', '-e','ADMIN_PASSWORD=synthetic-ci-only',
                '-e','DATABASE_URL=postgresql+psycopg://synthetic:synthetic-ci-only@db:5432/nwo_noc',
                '-e','APP_ENV=staging','-e','OFFLINE_MODE=true','-e','SYNTHETIC_MONITORING_ENABLED=true','-e','RF_SCHEDULER_ENABLED=true',
                *(['-e','NOC_MONITORING_STACK_PROFILE=1'] if stack_profile else []),
                '--entrypoint','python',backend,'-m','app.monitoring_combined' if combined else 'app.monitoring_longrun' if longrun else 'app.monitoring_mature' if mature else 'app.monitoring_extended' if extended else 'app.monitoring_soak' if soak else 'app.monitoring_benchmark',
                *(['--devices',str(devices)] if devices!=1000 and not (longrun or combined) else [])]
            scale=",'--devices','"+str(devices)+"'" if devices!=1000 else ''
            if combined_profile is not None:
                report['combined_single_profile']=combined_profile
            if storage_profile:
                driver=Path(__file__).with_name('storage_polling_fixture.py')
                entry=arguments.index('--entrypoint')
                from runner_runtime import fixture_mounts
                arguments[entry:entry]=[*fixture_mounts(fixture_files),
                    '-e','NOC_STORAGE_PROGRESS=1',
                    '-e','NOC_STORAGE_DIAGNOSTIC_PROFILE='+storage_profile,
                    *(['-e','NOC_STORAGE_COMBINED_CUSTOMERS='+str(storage_customers)] if storage_customers else [])]
                report['storage_diagnostic']=True
                report['storage_profile']=storage_profile
                report['storage_combined_customers']=storage_customers
                report['experimental_postgres_settings']=STORAGE_PROFILES[storage_profile]
                report['storage_fixture_sha256']=hashlib.sha256(driver.read_bytes()).hexdigest()
            if longrun or combined or storage_profile:
                # Inspect the actual created poller, then attest its own effective
                # cgroups before any app import/seed. No probe-container substitution.
                module='app.monitoring_matched' if matched_layout else 'app.monitoring_combined' if combined else 'app.monitoring_longrun'
                bootstrap="import json,runpy; from pathlib import Path; p={'cpu_max':Path('/sys/fs/cgroup/cpu.max').read_text().strip(),'memory_max':Path('/sys/fs/cgroup/memory.max').read_text().strip()}; q=p['cpu_max'].split(); assert len(q)==2 and q[0].isdigit() and q[1].isdigit() and int(q[0])==2*int(q[1]) and int(q[1])>0 and p['memory_max']=='805306368'; print(json.dumps({'qualified_resource':p}),flush=True); runpy.run_module('MODULE_NAME',run_name='__main__')".replace('MODULE_NAME',module)
                if storage_profile:
                    bootstrap=bootstrap.replace("runpy.run_module('"+module+"',run_name='__main__')", "import sys; sys.path.insert(0,'/diagnostic'); runpy.run_path('/diagnostic/storage_polling_fixture.py',run_name='__main__')")
                if longrun_customers is not None:bootstrap="import sys; sys.argv=['app.monitoring_longrun','--customers','"+str(longrun_customers)+"'"+scale+"]; "+bootstrap
                if combined_profile is not None and not matched_layout:bootstrap="import sys; sys.argv=['app.monitoring_combined','--customers','"+str(combined_profile)+"'"+scale+"]; "+bootstrap
                if matched_layout:bootstrap="import sys; sys.argv=['app.monitoring_matched','--layout','"+matched_layout+"']; "+bootstrap
                arguments[1]='create';arguments.remove('--rm');arguments[-2:]=['-c',bootstrap]
                command(arguments)
                config=json.loads(command(['docker','inspect','--format','{{json .HostConfig}}',prefix+'-poller']).stdout)
                if storage_profile:
                    from pg_storage import Sampler, container_snapshot
                    if not container_snapshot(database).get('available'):
                        raise ValueError('Actual PG storage cgroup unavailable; do not substitute host statistics')
                    storage_sampler=Sampler(database);storage_sampler.start()
                if storage_profile:
                    from runner_runtime import attach
                    result=attach(prefix+'-poller',output,timeout=7200 if storage_customers else 1800,run=command,
                                  **({} if storage_customers else {'preparation_timeout':1800}))
                else:
                    result=command(['docker','start','--attach',prefix+'-poller'],check=False,timeout=27000)
                if storage_profile:
                    time.sleep(1.2)  # Outside all timed rounds; allow asynchronous PG stats publication.
                    report['storage_observations']=storage_sampler.stop();storage_sampler=None
                attested=[json.loads(line)['qualified_resource'] for line in result.stdout.splitlines() if line.startswith('{"qualified_resource":')]
                if len(attested)!=1:raise ValueError('Actual poller runtime resource proof missing')
                report['execution_environment']['containers']['backend']=attested[0]|{'configured_nanocpus':config['NanoCpus'],'configured_memory':config['Memory']}
                from qualified_environment import validate as validate_environment
                validate_environment(report['execution_environment'])
            elif mature and support_load:
                import sys
                sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
                from support.mature_stream import stream as stream_mature
                windows=[]
                report['support_load_profiles']=windows
                def begin(depth):return start_support(database,backend,network,prefix,depth)
                def finish(depth,name):windows.append({'depth':depth,'result':finish_support(name)})
                arguments[2:2]=['-i']
                entry=arguments.index('--entrypoint')
                arguments[entry:entry]=['-e','NOC_MATURE_SUPPORT_COORDINATION=1']
                result=stream_mature(arguments,begin,finish,timeout=7200)
                report['support_load']=summarize_support_windows(windows)
            else:
                result=command(arguments,check=False,timeout=27000 if longrun else 7200 if mature else 4200 if extended else 2400 if soak else 1200)
            observation['after'] = database_evidence(database)
            rows=[row for l in result.stdout.splitlines() if l.startswith('{') for row in [json.loads(l)]
                  if not row.get('runner_progress') and 'qualified_resource' not in row]
            records.extend({'repeat':repeat,**row} for row in rows)
            if result.returncode:
                failure=output.with_suffix('.stderr.log')
                failure.parent.mkdir(parents=True,exist_ok=True)
                with open(failure,'x',opener=lambda path,flags:os.open(path,flags,0o600)) as stream:
                    stream.write(result.stderr.replace('synthetic-ci-only','[REDACTED]'))
                raise RuntimeError('Diagnostic/benchmark process failed; completed reports, protected stderr and journals retained')
            if mature and not combined and [r.get('seed_samples_per_device') for r in rows] != ([1000] if storage_profile else [0,60,100,1000,2000]):raise ValueError('Incomplete mature history profiles; all results retained')
            if [r.get('devices') for r in rows] != ([1000] if storage_profile else [devices]*(1 if combined_profile else 3) if combined else [devices]*5 if mature else [devices] if soak else standard_sizes(devices)):raise ValueError('Incomplete benchmark evidence')
            for row in rows:
                if row['samples_and_unique_receipts'] != row['devices']*expected_rounds or len(row['rounds']) != expected_rounds:raise ValueError('Lost sample/receipt evidence')
                if row.get('spool_parent') != 'explicit_private_volume':raise ValueError('Durable outbox profile was not used')
        samples=[round['elapsed_seconds'] for record in records if record['devices']==devices for round in record['rounds']]
        report['sustained'] = soak
        report.update(min_seconds=min(samples),median_seconds=statistics.median(samples),max_seconds=max(samples),
                      target_status='PASS' if max(samples)<=15 else 'FAIL', measured_rounds=len(samples))
        if combined:
            report['combined_diagnostic']=True
            report['scope']='Separate combined500/1000/2500 customer fixture workload,60real-clock rounds per profile; not a substitute for original acceptance or six-hour qualification'
            report['combined_result']='PASS' if max(samples)<=15 else 'FAIL'
        if matched_layout:
            report['matched_diagnostic']=True;report['matched_layout']=matched_layout;report['combined_result']='NOT TESTED'
            report['scope']='CounterbalancedA-F same-hardware component diagnosis;120real-clock rounds; cannot certify combined or six-hour acceptance'
        if mature:
            report['target_status']='NOT TESTED'
            report['mature_diagnostic']=True
        if extended:
            report['target_status']='NOT TESTED'
            report['extended_diagnostic']=True
            report['diagnostic_integrity']='PASS'
            report['scope']=('Separate721-round six-hour diagnostic with mature retained history' if longrun else 'Separate120-round real-clock60-minute diagnostic')+'; full workload, history and durability retained. Not performance acceptance; every slow round retained.'
        if stack_profile:
            report['target_status']='NOT TESTED'
            report['scope']='Diagnostic stack sampling execution only; not performance acceptance. Same per-round workload/resources; one diagnostic repeat.'
        if storage_profile:
            report['scope']=('Separate60-round real-clock combined storage control' if storage_customers else 'Separate six-round monitor-only storage control')+'; mature1000-history/identical observation overhead; NOT original, combined or six-hour acceptance'
    finally:
        controller_progress('cleanup','start')
        def cleanup(args, **kwargs):
            try:
                result=command(args, **kwargs)
                if result.returncode:report.setdefault('cleanup_errors',[]).append({'operation':args[1:3],'return_code':result.returncode})
                return result
            except (OSError,RuntimeError,subprocess.SubprocessError) as error:
                report.setdefault('cleanup_errors',[]).append({'operation':args[1:3],'type':type(error).__name__})
                return subprocess.CompletedProcess(args,1,'','')
        if storage_sampler is not None:
            try:
                report['storage_observations']=storage_sampler.stop()
            except (RuntimeError,OSError,subprocess.SubprocessError):
                report['storage_observations']={'samples':storage_sampler.samples,'errors':['Observer stop failed; incomplete diagnostic']}
        if storage_profile and owned_database:
            import re
            try:
                logs=cleanup(['docker','logs','--timestamps',database],check=False,timeout=30)
                if logs.returncode:raise ValueError('Checkpoint log unavailable')
                report['postgres_checkpoint_log']=[line for line in (logs.stdout+'\n'+logs.stderr).splitlines()
                    if re.search(r'\bLOG:\s+checkpoint (starting:|complete:)',line)]
            except (OSError,ValueError,subprocess.SubprocessError) as error:
                report['storage_observation_errors']=[{'operation':'checkpoint-log','type':type(error).__name__}]
        if support_owned:
            report['support_load']=finish_support(support_name)
        if (soak or mature) and owned_network:
            if storage_profile and not records:
                cleanup(['docker','stop','--time','20',prefix+'-poller'],check=False,timeout=30)
                logs=cleanup(['docker','logs',prefix+'-poller'],check=False,timeout=30).stdout
                report['storage_interrupted_records']=[]
                for line in logs.splitlines():
                    if not line.startswith('{'):continue
                    try:row=json.loads(line)
                    except ValueError:
                        report['interrupted_json_lines']=report.get('interrupted_json_lines',0)+1
                        continue
                    if row.get('storage_incomplete') or 'storage_transaction_events' in row or 'devices' in row:
                        report['storage_interrupted_records'].append(row)
            cleanup(['docker','rm','-f',prefix+'-poller'],check=False)
        if (soak or mature) and owned_spool:
            journal=cleanup(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',
                '--security-opt','no-new-privileges','--mount',f'type=volume,src={spool_volume},dst=/volume,readonly',
                '--entrypoint','python',backend,'-c',
                "from pathlib import Path; p=Path('/volume/soak-progress.jsonl'); print(p.read_text() if p.exists() else '',end='')"],check=False)
            output.parent.mkdir(parents=True,exist_ok=True)
            with open(output.with_suffix('.rounds.jsonl'),'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600)) as stream:stream.write(journal.stdout)
        if owned_database:cleanup(['docker','rm','-f',database],check=False)
        if owned_volume:cleanup(['docker','volume','rm',volume],check=False)
        if owned_spool:cleanup(['docker','volume','rm',spool_volume],check=False)
        if owned_network:cleanup(['docker','network','rm',network],check=False)
        output.parent.mkdir(parents=True,exist_ok=True)
        if fixture_stage is not None:fixture_stage.__exit__(None,None,None)
        controller_progress('cleanup','complete' if not report.get('cleanup_errors') else 'failed')
        controller_progress('controller_evidence_serialization','start')
        with open(output,'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600)) as stream:stream.write(json.dumps(report,indent=2)+'\n')
        controller_progress('controller_evidence_serialization','complete')
        print(json.dumps({'storage_profile':storage_profile,'retained_report':str(output),'scope':'DIAGNOSTIC ONLY'}) if storage_profile else json.dumps(report),flush=True)

    if report.get('cleanup_errors'):raise RuntimeError('Owned diagnostic cleanup incomplete; evidence retained')
    return report


def require_durable_profile(report, *, allow_storage_diagnostic=False):
    if report.get('storage_diagnostic') and not allow_storage_diagnostic:
        raise ValueError('Storage experiment cannot certify original acceptance')
    limits = {'backend_cpus':2,'backend_memory_mib':768,'database_cpus':2,
              'database_memory_mib':1024,'polling_threads':8,'pool_size':10}
    if 'support_load_limits' in report and report.get('support_load',{}).get('status')!='PASS':
        raise ValueError('Concurrent support acceptance failed; all evidence retained')
    if report.get('limits') != limits:
        raise ValueError('Benchmark resource profile changed; evidence retained')
    filesystems = report.get('volume_filesystems', {})
    if set(filesystems) != {'postgres', 'monitoring_outbox'} or any(
            fs != 'ext4'
            for fs in filesystems.values()):
        raise ValueError('Both persistent ext4 volume filesystems must be verified')
    settings = set(report.get('postgres_settings', []))
    if not {'fsync=on','full_page_writes=on','synchronous_commit=on'} <= settings:
        raise ValueError('PostgreSQL durability evidence is incomplete')


def standard_sizes(devices):
    return [size for size in (250,500,1000) if size<=devices]


def require_devices(devices):
    # 1000 stays the acceptance workload. 500 is the owner-approved capacity class of one
    # host (docs/release/PERFORMANCE-POLICY.md) and never proves 1000.
    if type(devices) is not int or devices not in (500,1000):raise ValueError('Designated 500 or 1000 device workload required')


def require_target(report, devices):
    require_devices(devices)
    if report.get('target_devices',1000)!=devices:raise ValueError('Report was measured for another device count')


def require_acceptance(report, *, devices=1000):
    require_target(report,devices)
    if report.get('extended_diagnostic') or report.get('mature_diagnostic') or any(r.get('extended_diagnostic') or r.get('mature_diagnostic') for r in report.get('records', [])):
        raise ValueError('Diagnostic execution cannot certify performance acceptance')
    """Release gate: recompute the complete original profile, never trust a label."""
    require_durable_profile(report)
    records = report.get('records', [])
    expected = {(repeat, size) for repeat in (1,2,3) for size in standard_sizes(devices)}
    identities = [(row.get('repeat'), row.get('devices')) for row in records]
    if len(records) != len(expected) or len(set(identities)) != len(expected) or set(identities) != expected:
        raise ValueError('All independent invocations and workload sizes required')
    times = []
    for row in records:
        if row.get('diagnostic_sampling_enabled'):
            raise ValueError('Diagnostic stack profiles cannot certify performance acceptance')
        size, rounds = row['devices'], row.get('rounds', [])
        if (row.get('spool_parent') != 'explicit_private_volume'
                or row.get('concurrency') != 8 or row.get('sites') != 40
                or row.get('samples_and_unique_receipts') != size*6
                or len(rounds) != 6 or [r.get('round') for r in rounds] != list(range(1,7))):
            raise ValueError('Incomplete durable sample/receipt/round evidence')
        for result in rounds:
            seconds = result.get('elapsed_seconds')
            if (isinstance(seconds, bool) or not isinstance(seconds, (float, int))
                    or not math.isfinite(seconds) or seconds <= 0
                    or result.get('samples') != size):
                raise ValueError('Invalid timing or missing samples')
            if result.get('phase_profile_inclusive', {}).get('durability.fsync', {}).get('calls', 0) < size*3:
                raise ValueError('File and directory fsync evidence is incomplete')
            if size == devices:
                times.append(seconds)
    if (len(times) != 18 or report.get('measured_rounds') != 18
            or report.get('target_seconds') != 15 or report.get('target_status') != 'PASS'
            or max(times) > 15):
        raise ValueError(f'Full durable {devices}-device 15-second target failed; complete evidence retained')


def require_soak(report, *, devices=1000):
    require_target(report,devices)
    if report.get('extended_diagnostic') or report.get('mature_diagnostic') or any(r.get('extended_diagnostic') or r.get('mature_diagnostic') for r in report.get('records', [])):
        raise ValueError('Diagnostic execution cannot certify performance acceptance')
    """Fail closed on weakened or incomplete sustained evidence; standard gate is unchanged."""
    rows=report.get('records',[])
    if len(rows)!=1 or not report.get('sustained'):
        raise ValueError('Complete sustained record required')
    row=rows[0]
    if row.get('diagnostic_sampling_enabled'):
        raise ValueError('Diagnostic stack profiles cannot certify performance acceptance')
    if (row.get('devices')!=devices or row.get('sites')!=40 or row.get('concurrency')!=8
        or not row.get('sustained') or isinstance(row.get('wall_seconds'),bool)
        or not isinstance(row.get('wall_seconds'),(float,int))
        or not math.isfinite(row['wall_seconds']) or row['wall_seconds']<1770
        or row.get('scheduled_interval_seconds')!=30 or row.get('samples_and_unique_receipts')!=devices*60
        or row.get('spool_parent')!='explicit_private_volume'):
        raise ValueError('Sustained workload or wall clock changed')
    rounds=row.get('rounds',[])
    if len(rounds)!=60 or [r.get('round') for r in rounds]!=list(range(1,61)):
        raise ValueError('All sustained rounds required')
    require_durable_profile(report)
    for result in rounds:
        seconds=result.get('elapsed_seconds')
        if (isinstance(seconds,bool) or not isinstance(seconds,(float,int))
            or not math.isfinite(seconds) or not 0 < seconds <= 15 or result.get('samples')!=devices
            or result.get('phase_profile_inclusive',{}).get('durability.fsync',{}).get('calls',0)<devices*3):
            raise ValueError('Sustained timing, samples or fsync requirement failed')
    if report.get('measured_rounds')!=60 or report.get('target_seconds')!=15 or report.get('target_status')!='PASS':
        raise ValueError('Sustained summary incomplete')


def require_mature(report, *, devices=1000):
    """Every retained-history depth, complete and within the unchanged 15-second target."""
    require_target(report,devices)
    profiles = report.get("records", [])
    if [r.get("seed_samples_per_device") for r in profiles] != [0, 60, 100, 1000, 2000]:
        raise ValueError("Every mature dataset profile required")
    for profile in profiles:
        depth = profile["seed_samples_per_device"]
        rows = profile.get("rounds", [])
        if (
            len(rows) != 6
            or profile.get("devices") != devices
            or profile.get("sites") != 40
        ):
            raise ValueError("Complete mature workload required")
        for n, row in enumerate(rows, 1):
            state = row.get("stability", {})
            if (
                row.get("round") != n
                or not 0 < row.get("elapsed_seconds", 0) <= 15
                or row.get("samples") != devices
                or state.get("samples") != (depth + n) * devices
                or state.get("receipts") != (depth + n) * devices
                or any(
                    state.get(k) != 0
                    for k in [
                        "leased",
                        "due",
                        "outbox",
                        "incorrect_device_counts",
                        "duplicate_sample_slots",
                        "incorrect_receipt_devices",
                    ]
                )
            ):
                raise ValueError(
                    "Mature performance/integrity remains unresolved; no rc.2"
                )
    return True


def require_isolation(companion):
    resources=companion.get('resources',{})
    quota=str(resources.get('cpu_max','')).split()
    if companion.get('round_correlation')!='nonblocking_shared_counter' or companion.get('execution_layout')!='isolated_process_same_cgroup' or resources!=companion.get('final_resources') or resources!=companion.get('parent_resources') or type(resources.get('cgroup_inode')) is not int or resources['cgroup_inode']<=0 or len(quota)!=2 or not all(x.isdecimal() for x in quota) or int(quota[1])<=0 or int(quota[0])!=2*int(quota[1]) or resources.get('memory_max')!='805306368':
        raise ValueError('Actual colocated API process must share the unchanged poller cgroup')
    return True


def require_matched(report):
    require_target(report,1000)
    require_durable_profile(report)
    from qualified_environment import validate
    validate(report.get('execution_environment',{}))
    expected=[m for m in 'ABCDEFFEDCBA' for _ in range(10)]
    if not report.get('matched_diagnostic') or report.get('matched_layout') not in ('inline','process') or len(report.get('records',[]))!=1:raise ValueError('Matched diagnosis required')
    row=report['records'][0];rounds=row.get('rounds',[])
    if row.get('devices')!=1000 or row.get('sites')!=40 or row.get('concurrency')!=8 or row.get('seed_samples_per_device')!=1000 or row.get('samples_and_unique_receipts')!=120000 or not row.get('sustained') or row.get('scheduled_interval_seconds')!=30 or row.get('wall_seconds',0)<3570 or len(rounds)!=120:raise ValueError('Complete mature counterbalanced diagnosis required')
    for n,(r,mode) in enumerate(zip(rounds,expected),1):
        if r.get('round')!=n or r.get('component_mode')!=mode or r.get('samples')!=1000 or r.get('stability',{}).get('samples')!=(1000+n)*1000 or r.get('stability',{}).get('receipts')!=(1000+n)*1000:raise ValueError('Matched round/integrity evidence incomplete')
    for r in rounds:
        state=r['stability'];pool=r.get('runtime_diagnostics',{}).get('pool',{})
        if any(state.get(k)!=0 for k in ('leased','due','outbox','incorrect_device_counts','duplicate_sample_slots','incorrect_receipt_devices')) or pool.get('checked_out')!=0 or pool.get('checkouts')!=pool.get('checkins') or r.get('phase_profile_inclusive',{}).get('durability.fsync',{}).get('calls',0)<3000:raise ValueError('Matched backlog/pool/durability incomplete')
    counts={m:sum(c.get('mode')==m for c in row.get('combined_workload',{}).get('cycles',[])) for m in 'BCDEF'}
    if any(n<40 for n in counts.values()):raise ValueError('Every matched component must actually execute')
    if report['matched_layout']=='process':require_isolation(row.get('combined_workload',{}))
    if row.get('combined_workload',{}).get('errors') or row.get('combined_workload',{}).get('pool_checked_out_at_stop')!=0:raise ValueError('Matched workload failed')
    return True

def require_six_hour(report, *, devices=1000):
    require_target(report,devices)
    require_durable_profile(report)
    from qualified_environment import validate
    validate(report.get('execution_environment',{}))
    rows=report.get('records',[])
    if len(rows)!=1 or report.get('verified_backend_source') is not True:raise ValueError('Exact-source six-hour evidence required')
    row=rows[0];rounds=row.get('rounds',[]);c=row.get('combined_workload',{})
    require_isolation(c)
    count=c.get('customer_mappings')
    if count not in (500,1000,2500) or c.get('errors')!=[] or c.get('pool_checked_out_at_stop')!=0 or c.get('worker_threads')!=1 or c.get('database_pool_size')!=1 or c.get('dashboard_http_concurrency')!=1 or not c.get('same_backend_resource_limit') or c.get('successful_authentications',0)<40 or len(c.get('cycles',[]))<1800 or c.get('fixture_http_requests',0)<280:raise ValueError('Continuous bounded combined activity required throughout six hours')
    for cycle in c['cycles']:
        if cycle.get('canonical_tickets')!=1 or cycle.get('summary',{}).get('active_services')!=count or cycle.get('summary',{}).get('active_customers')!=count or not cycle.get('summary',{}).get('counts_reconciled'):raise ValueError('Six-hour customer/ticket totals do not reconcile')
    if row.get('devices')!=devices or row.get('sites')!=40 or row.get('concurrency')!=8 or row.get('seed_samples_per_device')!=1000 or row.get('wall_seconds',0)<21600 or row.get('samples_and_unique_receipts')!=devices*721 or len(rounds)!=721:raise ValueError('Six full measured hours and original workload required')
    for n,r in enumerate(rounds,1):
        state=r.get('stability',{});pool=r.get('runtime_diagnostics',{}).get('pool',{})
        if r.get('round')!=n or not 0<r.get('elapsed_seconds',0)<=15 or r.get('samples')!=devices or state.get('samples')!=(1000+n)*devices or state.get('receipts')!=(1000+n)*devices or any(state.get(k)!=0 for k in ('leased','due','outbox','incorrect_device_counts','duplicate_sample_slots','incorrect_receipt_devices')) or pool.get('checked_out')!=0 or pool.get('checkouts')!=pool.get('checkins') or r.get('phase_profile_inclusive',{}).get('durability.fsync',{}).get('calls',0)<devices*3:raise ValueError('Six-hour performance/durability/integrity remains failed; every round retained')
    return True


def require_combined(report, *, profile=None, devices=1000):
    require_target(report,devices)
    from qualified_environment import validate
    if report.get('matched_diagnostic'):raise ValueError('Matched diagnosis cannot qualify combined workload')
    require_durable_profile(report)
    validate(report.get('execution_environment',{}))
    if profile is not None and profile not in (500,1000,2500):raise ValueError('Unknown combined profile')
    proofs=report.get('combined_execution_proofs')
    if proofs is not None:
        if [p.get('customer_mappings') for p in proofs]!=[500,1000,2500]:raise ValueError('Every independent runtime proof required')
        for proof in proofs:validate(proof.get('execution_environment',{}))
    expected=(profile,) if profile else (500,1000,2500)
    records=report.get('records',[])
    if profile is None and report.get('combined_single_profile') is not None:raise ValueError('One profile cannot qualify all capacities')
    if not report.get('combined_diagnostic') or len(records)!=len(expected) or report.get('combined_result')!='PASS':
        raise ValueError('Combined workload remains failed or incomplete; evidence retained')
    for count,row in zip(expected,records):
        companion=row.get('combined_workload',{})
        require_isolation(companion)
        if row.get('devices')!=devices or row.get('sites')!=40 or row.get('concurrency')!=8 or row.get('sustained') is not True or row.get('scheduled_interval_seconds')!=30 or row.get('seed_samples_per_device')!=1000 or len(row.get('rounds',[]))!=60 or row.get('samples_and_unique_receipts')!=devices*60 or row.get('wall_seconds',0)<1770:
            raise ValueError('Complete unchanged combined monitoring workload required')
        cycles=companion.get('cycles',[])
        if companion.get('customer_mappings')!=count or companion.get('errors')!=[] or companion.get('pool_checked_out_at_stop')!=0 or len(cycles)<100 or companion.get('fixture_http_requests',0)<20 or companion.get('successful_authentications',0)<2 or companion.get('worker_threads')!=1 or companion.get('dashboard_http_concurrency')!=1 or companion.get('database_pool_size')!=1 or not companion.get('same_backend_resource_limit'):
            raise ValueError('Bounded concurrent customer/support/bulk workload required')
        for cycle in cycles:
            summary=cycle.get('summary',{})
            if not 0<cycle.get('dashboard_http_seconds',0)<60 or summary.get('active_services')!=count or summary.get('active_customers')!=count or not summary.get('counts_reconciled') or cycle.get('canonical_tickets')!=1:
                raise ValueError('Combined canonical customer/ticket reconciliation failed')
        for n,r in enumerate(row['rounds'],1):
            state=r.get('stability',{})
            pool=r.get('runtime_diagnostics',{}).get('pool',{})
            if pool.get('checked_out')!=0 or pool.get('checkouts')!=pool.get('checkins') or r.get('phase_profile_inclusive',{}).get('durability.fsync',{}).get('calls',0)<devices*3:
                raise ValueError('Combined connection or filesystem durability evidence incomplete')
            if r.get('combined_customer_mappings')!=count or r.get('round')!=n or not 0<r.get('elapsed_seconds',0)<=15 or r.get('samples')!=devices or state.get('samples')!=(1000+n)*devices or state.get('receipts')!=(1000+n)*devices or any(state.get(k)!=0 for k in ('leased','due','outbox','incorrect_device_counts','duplicate_sample_slots','incorrect_receipt_devices')):
                raise ValueError('Combined performance or integrity failed; all rounds retained')
    return True


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',required=True)
    p.add_argument('--postgres',required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--require-target',action='store_true',
                   help='Fail after retaining evidence unless every full-durable round meets the unchanged target')
    p.add_argument('--soak',action='store_true',help='Additional 60-round real-clock durable soak; does not replace original benchmark')
    p.add_argument('--diagnostic-stacks',action='store_true',help='One separately labelled diagnostic repeat; cannot certify acceptance')
    p.add_argument('--verify-source',action='store_true',help='Bind mature or original profiles to exact committed backend source before rc.2 qualification')
    p.add_argument('--mature-diagnostic',action='store_true',help='Separate0/60/100/1000/2000 retained-samples/device diagnostics')
    p.add_argument('--six-hour-diagnostic',action='store_true',help='Separate721-round six-hour diagnostic; never acceptance')
    p.add_argument('--extended-diagnostic',action='store_true',help='Separate120-round60-minute diagnostic; never an acceptance substitute')
    p.add_argument('--matched-layout',choices=('inline','process'),help='Counterbalanced component diagnosis only, not qualification')
    p.add_argument('--longrun-customers',type=int,choices=(500,1000,2500),help='Approved concurrent workload for six-hour qualification')
    p.add_argument('--combined-profile',type=int,choices=(500,1000,2500),help='One independent combined profile; cannot alone qualify all capacities')
    p.add_argument('--combined-diagnostic',action='store_true',help='Separate shared-schema500/1000/2500 customer workload with60real-clock mature rounds each')
    p.add_argument('--support-load',action='store_true',help='Additional bounded synthetic support worker on the same durable PostgreSQL instance; original monitoring profile unchanged')
    p.add_argument('--storage-profile',choices=tuple(STORAGE_PROFILES),help='Separate fixed PG16 storage experiment; cannot certify acceptance')
    p.add_argument('--devices',type=int,choices=(500,1000),default=1000,help='Designated device count; 500 is a separate capacity class and never qualifies 1000')
    a=p.parse_args(argv)
    if a.devices!=1000 and (a.storage_profile or a.matched_layout or a.diagnostic_stacks or a.extended_diagnostic):p.error('Separate diagnostics keep the original 1000-device workload')
    if a.storage_profile and any((a.require_target,a.soak,a.diagnostic_stacks,a.extended_diagnostic,a.mature_diagnostic,a.six_hour_diagnostic,a.support_load,a.matched_layout,a.combined_profile,a.combined_diagnostic,a.longrun_customers)):
        p.error('Storage experiment is separate; never combine with an acceptance mode')
    if a.matched_layout and any((a.combined_diagnostic,a.six_hour_diagnostic,a.extended_diagnostic,a.mature_diagnostic,a.soak,a.require_target,a.support_load)):p.error('Separate matched diagnosis required')
    if a.longrun_customers and not a.six_hour_diagnostic:p.error('Choose six-hour diagnosis')
    if a.combined_profile is not None and not a.combined_diagnostic:p.error('Choose combined diagnostic for a single profile')
    if a.combined_diagnostic and any((a.support_load,a.require_target,a.soak,a.diagnostic_stacks,a.extended_diagnostic,a.six_hour_diagnostic,a.mature_diagnostic)):
        p.error('Combined diagnostic cannot replace original acceptance')
    if a.support_load and (a.diagnostic_stacks or a.extended_diagnostic or a.six_hour_diagnostic):p.error('Support load is supported only for original acceptance or mature paired diagnostics')
    if (a.mature_diagnostic or a.six_hour_diagnostic) and (a.require_target or a.soak or a.diagnostic_stacks or a.extended_diagnostic or (a.mature_diagnostic and a.six_hour_diagnostic)):
        p.error('Choose one separate diagnostic; never combine with acceptance')
    if a.extended_diagnostic and (a.require_target or a.soak or a.diagnostic_stacks):
        p.error('Extended diagnostic cannot certify or replace original acceptance')
    if a.diagnostic_stacks and (a.require_target or a.soak):
        p.error('Diagnostic stack sampling cannot replace standard or sustained acceptance')
    options={}
    if a.storage_profile:options={'storage_profile':a.storage_profile}
    elif a.matched_layout:options={'matched_layout':a.matched_layout}
    elif a.combined_diagnostic:options={'combined':True,'combined_profile':a.combined_profile}
    elif a.six_hour_diagnostic:options={'longrun':True,'longrun_customers':a.longrun_customers}
    elif a.mature_diagnostic:options={'mature':True,'verify_source':a.verify_source}
    elif a.extended_diagnostic:options={'extended':True}
    elif a.soak:options={'soak':True}
    elif a.diagnostic_stacks:options={'stack_profile':True}
    if a.support_load:options['support_load']=True
    if a.verify_source and a.require_target:options['verify_source']=True
    if a.devices!=1000:options['devices']=a.devices
    report=measure(a.backend,a.postgres,a.output,**options)

    if a.longrun_customers:require_six_hour(report,devices=a.devices)
    if a.storage_profile:
        from storage_experiments import require_storage
        require_storage(report)
    if a.matched_layout:require_matched(report)
    if a.combined_diagnostic:require_combined(report,profile=a.combined_profile,devices=a.devices)
    if a.require_target:
        require_soak(report,devices=a.devices) if a.soak else require_acceptance(report,devices=a.devices)


if __name__=='__main__':
    main()
