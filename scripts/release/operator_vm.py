"""Manual isolated-VM helper; frozen runner reuse, never production approval."""
import argparse
from contextlib import contextmanager
import fcntl
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import sys
import tarfile
import zipfile

SOURCE=TREE=KIT_ZIP=KIT_TAR='UNCONFIGURED'
BACKEND='sha256:37ec28432609619a6fa15fdc298c117b7b4861f2007e38652076a33358ba0f98'
POSTGRES='sha256:20f4c9b18dab953eb2d9c0b0fc1151562fb7b15d908b775e192d527fc8d27316'
REPO='https://github.com/treichhart1/nwo-noc.git'
ROOT_NAME='nwo-noc-qualification-unconfigured'
RUNS=set()


def configure(bundle):
    global SOURCE,TREE,KIT_ZIP,KIT_TAR,BACKEND,POSTGRES,ROOT_NAME,RUNS
    import re
    with zipfile.ZipFile(bundle) as archive:data=json.loads(archive.read('BUNDLE.json'))
    if set(data)!={'source','tree','kit_zip','kit_tar','backend','postgres','runs'}:
        raise ValueError('Exact nonsecret bundle identity required')
    for key in ('source','tree'):
        if not re.fullmatch('[0-9a-f]{40}',data[key]):raise ValueError('Frozen source identity required')
    for key in ('kit_zip','kit_tar'):
        if not re.fullmatch('[0-9a-f]{64}',data[key]):raise ValueError('Artifact digest required')
    for key in ('backend','postgres'):
        if not re.fullmatch('sha256:[0-9a-f]{64}',data[key]):raise ValueError('Immutable local image required')
    if len(data['runs'])!=2 or len(set(data['runs']))!=2 or any(type(v) is not int or v<=0 for v in data['runs']):
        raise ValueError('Two independently completed workflow identities required')
    SOURCE,TREE,KIT_ZIP,KIT_TAR=(data[k] for k in ('source','tree','kit_zip','kit_tar'))
    BACKEND,POSTGRES=data['backend'],data['postgres'];RUNS=set(data['runs'])
    ROOT_NAME='nwo-noc-qualification-'+SOURCE[:12]


JOBS={'backend','frontend','database-migrations','rf-postgres-integration','dependency-security','compose-validation',
      'Ubuntu 24.04 approved host package','Ubuntu 24.04 isolated installation and recovery',
      'Independent Ubuntu VM reboot and second-host recovery','WordPress public status acceptance',
      'WordPress signup and acquisition acceptance','WordPress cancellation and retention acceptance','RF offline release acceptance'}


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def strict_json(raw):
    def invalid(value):raise ValueError('Nonfinite JSON value')
    return json.loads(raw,parse_constant=invalid)


def private_json(path, value):
    with open(path,'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600)) as stream:
        json.dump(value,stream,indent=2,allow_nan=False);stream.write('\n')


def read_private(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode)&0o077:
        raise ValueError('Private regular state required: '+path.name)
    return json.loads(path.read_text())


def reuse_security(source,destination,identities,*,at=None):
    """Reuse only complete, current raw scans plus checksum-bound SPDX. No bypass."""
    at=at or datetime.now(timezone.utc)
    source=Path(source);destination=Path(destination)
    if not source.is_dir() or source.is_symlink():return False
    index=source/'sbom-index.json';summary=source/'summary.json'
    if not index.is_file() or index.is_symlink() or not summary.is_file() or summary.is_symlink():return False
    rows=json.loads(index.read_text());summaries=json.loads(summary.read_text());selected=[];contents={}
    import re
    for identity in identities:
        matches=[r for r in rows if r.get('image_id')==identity]
        if len(matches)!=1:return False
        row=matches[0]
        for key,pattern in [('scan',r'image-[0-9]+[.]json'),('sbom',r'sbom-image-[0-9]+[.]spdx[.]json')]:
            if not re.fullmatch(pattern,row.get(key,'')):raise ValueError('Invalid retained security filename')
            path=source/row[key]
            if path.is_symlink() or not path.is_file() or path.stat().st_size>50*1024**2:return False
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=row[key+'_sha256']:raise ValueError('Retained scan/SPDX checksum mismatch')
            contents[row[key]]=raw
        report=json.loads(contents[row['scan']]);spdx=json.loads(contents[row['sbom']])
        if report.get('Metadata',{}).get('ImageID')!=identity or not report.get('Results'):raise ValueError('Retained scanner identity missing')
        if any(v.get('Severity') in ('HIGH','CRITICAL') for r in report['Results'] for v in (r.get('Vulnerabilities') or [])):
            raise ValueError('Retained HIGH/CRITICAL finding requires review; never rescan hoping for a favorable result')
        created=datetime.fromisoformat(report['CreatedAt'].replace('Z','+00:00'))
        if created.tzinfo is None or not -300<=(at-created).total_seconds()<=86400:return False
        if spdx.get('spdxVersion')!='SPDX-2.3' or not spdx.get('packages'):raise ValueError('Complete retained SPDX required')
        if len([s for s in summaries if s.get('image_id')==identity])!=1:return False
        selected.append(row)
    contents['sbom-index.json']=(json.dumps(selected,indent=2)+'\n').encode()
    contents['summary.json']=(json.dumps([s for s in summaries if s['image_id'] in identities],indent=2)+'\n').encode()
    destination.mkdir(mode=0o700)
    for name,raw in contents.items():
        with open(destination/name,'xb') as stream:stream.write(raw)
        (destination/name).chmod(0o600)
    print('Reused current exact-image scan/SPDX evidence; no image download or rescan.',flush=True)
    return True


def verify_kit(raw, destination=None):
    if hashlib.sha256(raw).hexdigest()!=KIT_ZIP:raise ValueError('CI artifact ZIP checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names=archive.namelist()
        targets=[n for n in names if n.endswith('noc140c-qualification-runner-review-only.tar.gz')]
        if len(targets)!=1 or len(names)>10:raise ValueError('Unexpected artifact layout')
        info=archive.getinfo(targets[0])
        if info.file_size>2*1024**2:raise ValueError('Oversized runner archive')
        compressed=archive.read(targets[0])
    if hashlib.sha256(compressed).hexdigest()!=KIT_TAR:raise ValueError('Runner TAR checksum mismatch')
    entries={}
    with tarfile.open(fileobj=io.BytesIO(compressed),mode='r:gz') as archive:
        members=archive.getmembers()
        if not 1<=len(members)<=256 or sum(m.size for m in members)>20*1024**2:raise ValueError('Unexpected runner size/count')
        for m in members:
            p=PurePosixPath(m.name)
            if not m.isfile() or p.is_absolute() or '..' in p.parts or p.parts[0]!='noc140c-qualification-runner':
                raise ValueError('Unsafe runner archive entry')
            name='/'.join(p.parts[1:])
            if not name or name in entries:raise ValueError('Duplicate runner entry')
            entries[name]=archive.extractfile(m).read()
    source=json.loads(entries['SOURCE.json'])
    if source['source_commit']!=SOURCE or source['source_tree']!=TREE or source['production_authorized'] is not False:
        raise ValueError('Runner source identity/purpose mismatch')
    expected={}
    for line in entries['SHA256SUMS'].decode().splitlines():
        sha,name=line.split(None,1);name=name.strip()
        if name in expected:raise ValueError('Duplicate checksum')
        expected[name]=sha
    if set(expected)!=set(entries)-{'SHA256SUMS'}:raise ValueError('Incomplete runner checksum inventory')
    for name,sha in expected.items():
        if hashlib.sha256(entries[name]).hexdigest()!=sha:raise ValueError('Inner runner checksum mismatch')
    if destination:
        destination.mkdir(mode=0o700)
        for name,content in entries.items():
            path=destination/name;path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            with open(path,'xb') as stream:stream.write(content)
            path.chmod(0o600) # Restrictive host permissions intentional; existing runner stages readable copies.
    return entries


def review_ready(review):
    if review.get('source_commit')!=SOURCE or review.get('source_tree')!=TREE or review.get('review_complete') is not True:
        raise ValueError('Final CI review incomplete; do not request operator testing yet')
    jobs=review.get('jobs',[])
    identities={(j.get('run_id'),j.get('name')) for j in jobs}
    if len(jobs)!=26 or identities!={(run,name) for run in RUNS for name in JOBS} or any(j.get('status')!='completed' or not j.get('conclusion') for j in jobs):
        raise ValueError('All26 final CI conclusions required')
    failures=[j for j in jobs if j['conclusion']!='success']
    if failures:raise ValueError('All26 required jobs must pass before requesting another external baseline')
    if not review.get('native_smoke_passed_both_runs') or not review.get('image_security_passed_both_runs'):
        raise ValueError('Both native smoke and exact-image security evidence must be reviewed')
    if review.get('single_baseline_diagnostic_authorized') is not True:
        raise ValueError('Runner/security failures still block even an isolated baseline')
    if review.get('production_authorized') is not False:raise ValueError('Production authorization forbidden')


class Operator:
    def __init__(self, root, bundle):
        self.root=Path(root).absolute();self.bundle=Path(bundle).absolute()
        self.source=self.root/'source';self.evidence=self.root/'evidence'
        self.stage='initialization';self.number=0

    def run(self,label,args,*,cwd=None,timeout=1200,stream=False):
        self.stage=label;self.number+=1
        print(label,flush=True)
        prefix=self.evidence/(f'command-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")}-{self.number}')
        stdout=Path(str(prefix)+'.stdout.log');stderr=Path(str(prefix)+'.stderr.log')
        self.last_stdout=stdout
        def private(path):return open(path,'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600))
        env=dict(os.environ,GIT_TERMINAL_PROMPT='0')
        with private(stdout) as out,private(stderr) as err:
            if stream:
                process=subprocess.Popen(args,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=err,text=True)
                try:
                    for line in process.stdout:
                        out.write(line);out.flush()
                        try:row=json.loads(line)
                        except ValueError:continue
                        if isinstance(row,dict) and (row.get('runner_heartbeat') or row.get('runner_controller_progress')):
                            if row.get('runner_heartbeat'):
                                progress=row.get('last_progress') or {}
                                print('Attach elapsed '+str(row.get('elapsed_seconds'))+'s | phase '+str(progress.get('phase','NOT VERIFIED'))+
                                      ' | round '+str(progress.get('round','?'))+' | last verified '+str(progress.get('last_completed_round','?')),flush=True)
                            else:
                                progress=row['runner_controller_progress']
                                print(str(progress.get('phase'))+': '+str(progress.get('event')),flush=True)
                    code=process.wait()
                except BaseException:
                    # The foreground child receives terminal SIGINT too. Allow its
                    # existing finally/owned-resource cleanup to finish; never rerun.
                    if process.poll() is None:
                        try:process.wait(timeout=90)
                        except subprocess.TimeoutExpired:
                            private_json(self.evidence/'CONTROLLER-STILL-RUNNING.json',{'pid':process.pid,'snapshot_incomplete':True,'automatic_retry':False})
                    raise
                finally:process.stdout.close()
            else:
                result=subprocess.run(args,cwd=cwd,env=env,stdout=out,stderr=err,text=True,timeout=timeout)
                code=result.returncode
        if code:raise RuntimeError(label+' failed; protected logs: '+stdout.name+' / '+stderr.name)
        return stdout.read_text()

    def script(self,label,name,*args,stream=False):
        # All code comes from the clean, pinned checkout, never an arbitrary URL.
        return self.run(label,[sys.executable,str(self.source/'scripts/release'/name),*map(str,args)],cwd=self.source,stream=stream)

    def verify_source(self):
        if self.run('Verify source commit',['git','rev-parse','HEAD'],cwd=self.source).strip()!=SOURCE:raise ValueError('Wrong source commit')
        if self.run('Verify source tree',['git','rev-parse','HEAD^{tree}'],cwd=self.source).strip()!=TREE:raise ValueError('Wrong source tree')
        if self.run('Verify clean checkout',['git','status','--porcelain'],cwd=self.source).strip():raise ValueError('Dirty checkout; preserve it and stop')

    def assert_idle(self):
        running=self.run('Check isolated VM has no active containers',['docker','ps','--format','{{.Names}}'],timeout=30).strip()
        if running:raise ValueError('Existing containers are running; preserve/review their evidence first. Nothing was stopped.')

    @contextmanager
    def baseline_lock(self):
        fd=os.open(self.root/'READY.json',os.O_RDONLY|os.O_NOFOLLOW)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('Regular invocation lock required')
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('Another baseline invocation is active; no second preflight or benchmark started')
            yield
        finally:os.close(fd)

    def images(self):
        for image in (BACKEND,POSTGRES):
            if self.run('Verify existing immutable image',['docker','image','inspect','--format','{{.Id}}',image],timeout=30).strip()!=image:
                raise ValueError('Missing/mismatched approved image; no automatic rebuild or substitution')

    def prepare(self,auth,lease):
        if self.root.exists():raise ValueError('Preparation directory already exists; preserved. No automatic retries or deletion.')
        for executable in ('git','docker','findmnt','df','timedatectl'):
            if not shutil.which(executable):raise ValueError('Required existing dependency missing: '+executable+'; no infrastructure changes performed')
        if sys.version_info<(3,12):raise ValueError('Python3.12+ required on existing Ubuntu24.04 VM')
        with zipfile.ZipFile(self.bundle) as archive:
            review=json.loads(archive.read('CI-REVIEW.json'));review_ready(review)
            kit=archive.read('runner-artifact.zip');entries=verify_kit(kit)
        if not auth.strip():raise ValueError('Nonsecret isolated-test authorization reference required')
        try:expiry=datetime.fromisoformat(lease.replace('Z','+00:00'))
        except ValueError:raise ValueError('Valid timezone-aware UTC ISO8601 lease expiry required; entered value is not logged') from None
        if expiry.tzinfo is None or (expiry-datetime.now(timezone.utc)).total_seconds()<5*3600:
            raise ValueError('Actual reserved UTC lease with at least five hours remaining required; do not fabricate a lease')
        self.root.mkdir(mode=0o700,parents=False);self.evidence.mkdir(mode=0o700)
        private_json(self.root/'PREPARATION.json',{'source':SOURCE,'tree':TREE,'purpose':'single isolated ProfileA diagnostic only','production_authorized':False})
        try:
            old_roots=(Path('/srv/noc-qualification'),Path.home()/'nwo-noc-qualification-1e1316a')
            private_json(self.evidence/'PREVIOUS-ATTEMPTS.json',capture_previous(old_roots))
            verify_kit(kit,self.root/'runner-kit')
            reference=Path('/srv/noc-qualification/source')
            extra=['--reference-if-able',str(reference),'--dissociate'] if (reference/'.git').is_dir() else []
            self.run('Clone reviewed source',['git','clone',*extra,REPO,str(self.source)],timeout=600)
            self.run('Check out exact source',['git','checkout','--detach',SOURCE],cwd=self.source,timeout=60)
            self.verify_source()
            for name,content in entries.items():
                if name in ('SOURCE.json','SHA256SUMS'):continue
                if (self.source/name).read_bytes()!=content:raise ValueError('Kit/source file mismatch: '+name)
            self.run('Inspect existing host prerequisites',[sys.executable,str(self.source/'scripts/release/qualified_environment.py')],cwd=self.source,timeout=60)
            self.images();self.assert_idle()
            security=self.root/'security'
            if not any(reuse_security(old/'security',security,(BACKEND,POSTGRES)) for old in old_roots):
                self.script('Fresh exact-image security scans','image_security.py','--require-no-high','--output',security,BACKEND,POSTGRES)
                self.script('Generate SPDX inventories','image_sbom.py',security)
            self.script('Retain unsigned provenance','build_provenance.py',security)
            self.script('Retain license inventory','license_inventory.py',security,'--output',security/'license-inventory.json')
            self.script('Prepare existing reviewed inputs','qualification_runner.py','prepare','--backend',BACKEND,'--postgres',POSTGRES,
                        '--security',security,'--customers','500','--authorization-reference',auth,'--lease-expires-at',lease,'--inputs',self.root/'inputs.json')
            self.script('Full existing preflight and enforcement probes','qualified_environment.py','--inputs',self.root/'inputs.json','--evidence',self.evidence,
                        '--phase','matched','--probe-runtime','--output',self.evidence/'prepare-preflight.json')
            self.script('Existing bounded Docker smoke under077','storage_smoke.py','--backend',BACKEND,'--postgres',POSTGRES,'--output',self.evidence/'smoke.json','--execute')
            smoke=json.loads((self.evidence/'smoke.json').read_text())
            if smoke.get('status')!='PASS':raise ValueError('Smoke did not pass')
            state={'source':SOURCE,'tree':TREE,'backend':BACKEND,'postgres':POSTGRES,'bundle_sha256':digest(self.bundle),
                   'inputs_sha256':digest(self.root/'inputs.json'),'smoke_sha256':digest(self.evidence/'smoke.json'),'status':'READY FOR ONE BASELINE',
                   'production_authorized':False}
            private_json(self.root/'READY.json',state)
            print('READY FOR ONE INSTRUMENTED PROFILE A. No baseline has run.',flush=True)
        except BaseException as error:
            private_json(self.root/'PREPARATION-FAILED.json',{'phase':self.stage,'error_type':type(error).__name__,'baseline_executed':False})
            raise

    def baseline(self):
        state=read_private(self.root/'READY.json')
        with self.baseline_lock():self._baseline(state)

    def _baseline(self,state):
        if any(state.get(k)!=v for k,v in {'source':SOURCE,'tree':TREE,'backend':BACKEND,'postgres':POSTGRES,'status':'READY FOR ONE BASELINE','production_authorized':False}.items()):
            raise ValueError('Prepared state mismatch')
        if state['bundle_sha256']!=digest(self.bundle) or state['inputs_sha256']!=digest(self.root/'inputs.json') or state['smoke_sha256']!=digest(self.evidence/'smoke.json'):
            raise ValueError('Prepared approval/smoke/bundle changed')
        if (self.root/'BASELINE-STARTED.json').exists() or (self.root/'BASELINE-STARTED.json').is_symlink():
            raise ValueError('Baseline already attempted; preserved. No automatic repeat or eight-trial execution.')
        self.verify_source();self.images();self.assert_idle()
        preflight=self.evidence/('baseline-preflight-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json')
        self.script('Revalidate current scans, lease and actual enforcement','qualified_environment.py','--inputs',self.root/'inputs.json','--evidence',self.evidence,
                    '--phase','matched','--probe-runtime','--output',preflight)
        private_json(self.root/'BASELINE-STARTED.json',{'at':datetime.now(timezone.utc).isoformat(),'profile':'A','automatic_retries':0})
        failure=None
        try:
            self.script('Execute ONE original six-round mature Profile A','pilot_benchmark.py','--backend',BACKEND,'--postgres',POSTGRES,
                        '--output',self.evidence/'baseline-A.json','--storage-profile','A',stream=True)
        except BaseException as error:failure=error
        finally:
            summary=summarize(self.evidence/'baseline-A.json',completed=failure is None,controller_stdout=getattr(self,'last_stdout',None))
            private_json(self.evidence/'BASELINE-SUMMARY.json',summary)
            self.export()
            compact={'status':summary['status'],'round_seconds':[r['seconds'] for r in summary['rounds']],
                     'rounds_exceeding15':summary['rounds_exceeding15'],'seed_seconds':(summary['preparation'] or [{}])[0].get('seed_seconds',summary['observed_seed_wrapper_seconds']),
                     'backfill_seconds':(summary['preparation'] or [{}])[0].get('backfill_seconds'),
                     'controller_phase_intervals':summary['controller_phase_intervals'],'timed_out':summary['timed_out'],
                     'deadline_progress':summary['deadline_progress'],'full_phase_report':str(self.evidence/'BASELINE-SUMMARY.json'),
                     'production_authorized':False}
            print(json.dumps(compact,indent=2),flush=True)
        if failure:raise failure
        if summary['status']!='BASELINE DIAGNOSTIC COMPLETED':raise RuntimeError('Incomplete baseline evidence; inspect the retained packet')
        if summary['rounds_exceeding15']:raise RuntimeError('15-second timing requirement failed; measurements retained; no automatic repeat')

    def export(self):
        ready=read_private(self.root/'READY.json')
        private_json(self.evidence/'RUN-MANIFEST.json',{'source_commit':SOURCE,'source_tree':TREE,'backend':BACKEND,'postgres':POSTGRES,
                     'launcher_sha256':ready['bundle_sha256'],'reviewed_inputs_sha256':ready['inputs_sha256'],
                     'prepared_smoke_sha256':ready['smoke_sha256'],'automatic_retries':0,'full_matrix_started':False,
                     'scope':'Single isolated ProfileA diagnostic. Original quotas/workload/durability/15s target unchanged; separate1800s preparation and1800s execution budgets.',
                     'production_authorized':False})
        files=[]
        for directory in ('evidence','security','runner-kit'):
            files.extend(p for p in (self.root/directory).rglob('*') if p.is_file() and not p.is_symlink())
        checks=''.join(digest(p)+'  '+p.relative_to(self.root).as_posix()+'\n' for p in sorted(files))
        with open(self.root/'EVIDENCE-SHA256SUMS','x') as stream:stream.write(checks)
        target=self.root/'baseline-evidence.tar.gz'
        # Only synthetic whitelisted files; never source/.git, private inputs or host env.
        with open(target,'xb') as raw,tarfile.open(fileobj=raw,mode='w:gz') as archive:
            for path in sorted(files):archive.add(path,arcname=path.relative_to(self.root).as_posix(),recursive=False)
            archive.add(self.root/'EVIDENCE-SHA256SUMS',arcname='EVIDENCE-SHA256SUMS')
        with open(self.root/'baseline-evidence.tar.gz.sha256','x') as stream:stream.write(digest(target)+'  '+target.name+'\n')
        print('Private evidence: '+str(target),flush=True)


def json_lines(path):
    if not path.exists():return
    with path.open() as stream:
        while True:
            line=stream.readline(262145)
            if not line:break
            if len(line)>262144:
                while line and not line.endswith('\n'):line=stream.readline(262145)
                continue # Large complete/partial result is retained in the original file, not a progress event.
            try:row=strict_json(line)
            except ValueError:continue
            if isinstance(row,dict):yield row


def capture_previous(roots):
    """Read bounded synthetic baseline evidence only; never modify old attempts."""
    records=[];seen=set();truncated=False
    for root in map(Path,roots):
        if not root.is_dir() or root.is_symlink():continue
        for folder,dirs,files in os.walk(root,followlinks=False):
            depth=len(Path(folder).relative_to(root).parts)
            dirs[:]=[] if depth>=4 else [d for d in dirs if d not in {'.git','source','keys','security','images','node_modules','.private'}]
            for name in sorted(files):
                if not (name.startswith(('baseline-A','trial-1-A')) and (name.endswith('.json') or name.endswith('.rounds.jsonl'))):continue
                if name.endswith('.attach.json'):continue
                file=Path(folder)/name
                if file.is_symlink() or not file.is_file() or file.stat().st_size>50*1024**2:continue
                report=Path(str(file).replace('.rounds.jsonl','.json'))
                if report in seen:continue
                seen.add(report)
                if len(records)>=100:truncated=True;break
                records.append({'path':str(file),'sha256':digest(file),'summary':summarize(report,completed=False),
                                'scope':'Observed historical evidence only; not re-executed or qualified'})
    return {'attempts':records,'bounded_inventory_truncated':truncated,'originals_modified':False,
            'older_removed_vm_records':'May be unrecoverable per operator; absence is never a passing result'}


def summarize(path,*,completed,controller_stdout=None):
    path=Path(path);errors=[]
    def document(file):
        if not file.exists():return {}
        try:
            value=strict_json(file.read_text())
            if not isinstance(value,dict):raise ValueError('Object required')
            return value
        except (OSError,ValueError) as error:
            errors.append({'file':file.name,'type':type(error).__name__});return {}
    report=document(path)
    attach_path=path.with_suffix('.attach.json');attach=document(attach_path)
    rows=report.get('records',[])+report.get('storage_interrupted_records',[])
    preparation=[row.get('mature_preparation') for row in rows if row.get('mature_preparation')]
    rounds={}
    for row in rows:
        for r in row.get('rounds',[]):rounds[r['round']]=r
    for r in json_lines(path.with_suffix('.rounds.jsonl')):rounds[r['round']]=r
    observed=list(json_lines(path.with_suffix('.attach.stdout.log')))
    starts={};phases=[]
    for row in observed:
        if row.get('runner_progress') is not True:continue
        key=(row.get('phase'),row.get('round'))
        if row.get('event')=='phase_start':starts[key]=row.get('elapsed_seconds')
        if row.get('event')=='phase_complete' and key in starts:
            end=row.get('elapsed_seconds');start=starts.pop(key)
            if type(start) in (int,float) and type(end) in (int,float) and math.isfinite(start) and math.isfinite(end) and end>=start:
                phases.append({'phase':key[0],'round':key[1],'seconds':round(end-start,3)})
    values=[r.get('elapsed_seconds') for _,r in sorted(rounds.items())]
    valid=bool(values) and all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in values)
    controller=list(report.get('controller_progress',[]))
    if controller_stdout:
        controller.extend(row['runner_controller_progress'] for row in json_lines(Path(controller_stdout)) if isinstance(row.get('runner_controller_progress'),dict))
    seen=set();controller_starts={};controller_intervals=[]
    for row in controller:
        key=(row.get('phase'),row.get('event'),row.get('monotonic_ns'))
        if key in seen:continue
        seen.add(key);phase=row.get('phase');at=row.get('monotonic_ns')
        if row.get('event')=='start':controller_starts[phase]=at
        if row.get('event')=='complete' and phase in controller_starts:
            start=controller_starts.pop(phase)
            if type(start) is int and type(at) is int and at>=start:controller_intervals.append({'phase':phase,'seconds':round((at-start)/1e9,6)})
    valid_complete=completed and len(rounds)==6 and set(rounds)==set(range(1,7)) and valid and not errors
    return {'status':'BASELINE DIAGNOSTIC COMPLETED' if valid_complete else 'FAILED/INTERRUPTED; EVIDENCE RETAINED',
            'profile':'A','expected_rounds':6,'retained_rounds':len(rounds),
            'rounds':[{'round':n,'seconds':r.get('elapsed_seconds'),'samples':r.get('samples'),'stability':r.get('stability')} for n,r in sorted(rounds.items())],
            'rounds_exceeding15':sum(v>15 for v in values) if valid else None,
            'timing_status':('FAIL' if any(v>15 for v in values) else 'WITHIN15 FOR OBSERVED ROUNDS ONLY') if valid else 'NOT VERIFIED',
            'preparation':preparation or None,'observed_seed_wrapper_seconds':next((p['seconds'] for p in phases if p['phase']=='historical_seeding'),None),
            'explicit_completed_phase_intervals':phases,'controller_phase_intervals':controller_intervals,'parse_errors':errors,
            'phase_interval_scope':'Observer wrappers only; repeated backfill intervals exclude commit time. Original mature_preparation is authoritative when available. No overlapping interval totals are invented.',
            'timed_out':attach.get('timed_out'),'phase_budgets':attach.get('phase_budgets'),'deadline_progress':attach.get('deadline_progress'),
            'termination_progress':attach.get('last_progress'),'storage_observations_present':bool(report.get('storage_observations')),
            'timeout_cause':'Last observed phase is evidence, not sole storage/CPU causation' if attach.get('timed_out') else None,
            'software_qualified':False,'six_hour_executed':False,'production_authorized':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('prepare','baseline'))
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--workspace',type=Path,default=Path.home()/ROOT_NAME)
    args=parser.parse_args();os.umask(0o077)
    if not args.execute:
        print(json.dumps({'status':'PLAN ONLY','mode':args.mode,'source':SOURCE,'workspace':str(args.workspace),
                          'host_config_changes':False,'baseline_automatic_retries':0,'full_matrix':False}));return
    operator=Operator(args.workspace,Path(sys.argv[0]))
    try:
        if args.mode=='prepare':
            auth=input('Nonsecret isolated-test authorization reference: ').strip()
            lease=input('Actual reserved UTC expiry (at least5h remaining; allow preparation margin): ').strip()
            operator.prepare(auth,lease)
        else:operator.baseline()
    except Exception as error:
        print(json.dumps({'status':'BLOCKED/FAILED','phase':operator.stage,'type':type(error).__name__,'reason':str(error),
                          'evidence_directory':str(operator.evidence),'production_authorized':False}),file=sys.stderr)
        raise SystemExit(2)


if __name__=='__main__':
    configure(Path(sys.argv[0]))
    main()
