"""Isolated test-runner preflight. No production authorization or host changes.

Default inspection is read-only. Explicit runtime probes create/remove ONLY two
private, networkless containers using the reviewed backend image. Their quotas
are diagnostic probes, not substitutes for actual poller/database attestations.
"""
import argparse
from datetime import datetime,timezone,timedelta
import hashlib,json,os,re,shutil,stat,subprocess,uuid
from pathlib import Path
from qualified_environment import read_host,require_host
from runtime_versions import parse_version,supported_compose

IMAGE=re.compile(r'sha256:[0-9a-f]{64}')
MIN_FREE=80*1024**3
HOURS={'original':4,'combined':12,'six-hour':8,'matched':5,'storage-controls':20}


def call(args,**kw):
    return subprocess.run(args,text=True,capture_output=True,check=True,timeout=kw.pop('timeout',30),**kw).stdout.strip()


def inputs(path,*,phase,at=None):
    at=at or datetime.now(timezone.utc);path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>65536 or stat.S_IMODE(path.stat().st_mode)&0o077:raise ValueError('Private regular0600qualification input file required')
    data=json.loads(path.read_text())
    if set(data)-{'devices'}!={'purpose','source_commit','source_tree','authorization_reference','lease_expires_at','customer_profile','backend','postgres'} or not re.fullmatch('[0-9a-f]{40}',str(data.get('source_commit',''))) or not re.fullmatch('[0-9a-f]{40}',str(data.get('source_tree',''))):raise ValueError('Exact qualification input schema/source required; never include credentials')
    if data.get('purpose')!='offline-qualification-only' or not isinstance(data.get('authorization_reference'),str) or not data['authorization_reference'].strip():raise ValueError('Explicit isolated test authorization required; never production approval')
    expires=datetime.fromisoformat(data['lease_expires_at'].replace('Z','+00:00'))
    if expires.tzinfo is None or expires-at<timedelta(hours=HOURS[phase]):raise ValueError(f'{phase} requires at least{HOURS[phase]}hours remaining execution lease,including preparation/evidence')
    if type(data.get('customer_profile')) is not int or data['customer_profile'] not in (500,1000,2500):raise ValueError('Reviewed customer profile required')
    if type(data.get('devices',1000)) is not int or data.get('devices',1000) not in (500,1000):raise ValueError('Designated 500 or 1000 device workload required')
    for role in ['backend','postgres']:
        item=data[role]
        if set(item)!={'image_id','scan','scan_sha256'}:raise ValueError('Image input schema rejected')
        if not IMAGE.fullmatch(item['image_id']):raise ValueError('Exact immutable image identities required')
        scan=Path(item['scan']);raw=scan.read_bytes()
        if len(raw)>50*1024**2 or hashlib.sha256(raw).hexdigest()!=item['scan_sha256']:raise ValueError('Reviewed full scan checksum mismatch')
        report=json.loads(raw)
        if report.get('Metadata',{}).get('ImageID')!=item['image_id'] or not report.get('Results'):raise ValueError('Full scanner identity/results missing')
        if any(v.get('Severity') in ['HIGH','CRITICAL'] for r in report['Results'] for v in r.get('Vulnerabilities',[])):raise ValueError('HIGH/CRITICAL finding remains; scanner gates cannot be bypassed')
        created=datetime.fromisoformat(report['CreatedAt'].replace('Z','+00:00'))
        if created.tzinfo is None or not -300<=(at-created).total_seconds()<=86400:raise ValueError('Current24-hour exact-image scan required')
    return data


def runtime_probes(image,run=call):
    """Exercise enforcement, then remove only freshly generated owned names."""
    if not IMAGE.fullmatch(image):raise ValueError('Approved immutable probe image required')
    names=['noc140c-probe-'+uuid.uuid4().hex[:12] for _ in range(2)]
    base=['--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','64m','--memory-swap','64m','--entrypoint','python']
    owned=[]
    try:
        code="import json,time;from pathlib import Path;t=time.monotonic();\nwhile time.monotonic()-t<3:pass\np=Path('/sys/fs/cgroup');print(json.dumps({'quota':(p/'cpu.max').read_text().strip(),'stat':(p/'cpu.stat').read_text()}))"
        run(['docker','create','--name',names[0],'--cpus','0.5',*base,image,'-c',code]);owned.append(names[0]);cpu=json.loads(run(['docker','start','--attach',names[0]],timeout=20));fields=dict(line.split() for line in cpu['stat'].splitlines());q=cpu['quota'].split()
        if len(q)!=2 or not all(x.isdecimal() for x in q) or int(q[0])*2!=int(q[1]) or int(fields.get('nr_throttled',0))<1:raise ValueError('Kernel CPU enforcement probe failed')
        run(['docker','create','--name',names[1],'--cpus','0.5',*base,image,'-c','x=bytearray(96*1024**2);print(len(x))']);owned.append(names[1])
        try:run(['docker','start','--attach',names[1]],timeout=20)
        except subprocess.CalledProcessError:pass
        state=json.loads(run(['docker','inspect','--format','{{json .State}}',names[1]]))
        if state.get('OOMKilled') is not True or state.get('ExitCode')!=137:raise ValueError('Kernel memory enforcement probe failed')
        return {'cpu_throttling_verified':True,'memory_limit_oom_verified':True,'scope':'Separate networkless enforcement probes; actual measured poller/database still require their own cgroup proofs'}
    finally:
        failed=[]
        for name in owned:
            try:run(['docker','rm','-f',name])
            except subprocess.CalledProcessError:failed.append(name)
        if failed:raise ValueError('Owned enforcement probe cleanup failed: '+','.join(failed))


def preflight(path,evidence,phase,*,probe=False):
    rows=[];data=None
    def check(name,fn,remedy):
        try:value=fn();rows.append({'check':name,'status':'PASS','evidence':value});return value
        except (ValueError,KeyError,OSError,subprocess.SubprocessError,TypeError) as e:
            rows.append({'check':name,'status':'BLOCKED','reason':str(e)[:300] if isinstance(e,ValueError) else type(e).__name__,'remediation':remedy});return None
    host=check('docker_cgroup_host',lambda:read_host(),'Install supported Docker on isolatedUbuntu24.04 with cgroupv2/systemd and>=4availableCPUs; never bypass driver none.')
    if host:check('enforced_host_profile',lambda:require_host(host),'Use cgroupv2/systemd or cgroupfs,>=4CPUs. The current Cloud is not qualified.')
    def platform():
        release=dict(line.split('=',1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
        if release.get('ID','').strip('"')!='ubuntu' or release.get('VERSION_ID','').strip('"')!='24.04':raise ValueError('Ubuntu24.04 required')
        if len(os.sched_getaffinity(0))<4:raise ValueError('Controller affinity exposes fewer than4CPUs')
        if call(['timedatectl','show','--property=NTPSynchronized','--value'])!='yes':raise ValueError('Time synchronization not verified')
        return {'ubuntu':'24.04','available_cpu_affinity':len(os.sched_getaffinity(0)),'time_synchronized':True}
    check('ubuntu_cpu_time',platform,'UseUbuntu24.04/amd64,at least4availableCPUs andapprovedNTP. Do not fake clock synchronization.')
    def versions():
        endpoint=os.environ.get('DOCKER_HOST') or json.loads(call(['docker','context','inspect','--format','{{json .Endpoints.docker.Host}}']))
        if not endpoint.startswith('unix:///'):raise ValueError('Local Unix Docker endpoint required for filesystem/resource proof')
        info=json.loads(call(['docker','info','--format','{{json .}}']))
        if info.get('Driver') not in ('overlay2','overlayfs'):raise ValueError('Supported overlay2/overlayfs image storage required; measured volumes must still beext4')
        engine=call(['docker','version','--format','{{.Server.Version}}']);compose=call(['docker','compose','version','--short']).lstrip('v')
        version=parse_version(engine)
        if not version or version[0]<28 or not supported_compose(parse_version(compose)):raise ValueError('Docker>=28 and supported Compose2>=2.24 or5.8.1 required')
        return {'docker':engine,'compose':compose}
    check('runtime_versions',versions,'Preserve existing compatible Docker>=28 and Compose2>=2.24 or verified5.8.1; unknown versions require review.')
    def storage():
        e=Path(evidence).resolve(strict=True)
        if not e.is_dir() or not os.access(e,os.W_OK) or stat.S_IMODE(e.stat().st_mode)&0o077:raise ValueError('Private writable0700evidence directory required')
        root=Path(__file__).resolve().parents[2]
        if e.is_relative_to(root):raise ValueError('Evidence must be outside the clean source checkout')
        docker=Path(json.loads(call(['docker','info','--format','{{json .}}']))['DockerRootDir'])
        result={}
        for name,target in [('evidence',e),('docker',docker)]:
            fs=call(['findmnt','-n','-o','FSTYPE','--target',str(target)]);free=shutil.disk_usage(target).free
            from qualified_environment import require_storage_mount
            options=call(['findmnt','-n','-o','OPTIONS','--target',str(target)])
            mount=require_storage_mount(fs,options)
            if fs!='ext4' or free<MIN_FREE:raise ValueError(name+' requires persistentext4 and>=80GiBfree; no overlay/VFS/tmpfs substitution')
            result[name]={**mount,'free_bytes':free}
        return result
    check('persistent_storage',storage,'Prepare private evidence and Docker data on persistentext4 with write barriers/recovery enabled; recommend200GiBSSD/NVMe. Never format/remount an unreviewed device. Obtain independent backing-storage flush evidence.')
    data=check('reviewed_inputs_and_lifetime',lambda:inputs(path,phase=phase),'Review source/image/scans,authorize only the isolated test,and attest an execution lease long enough for preparation+measurements+collection. Future uptime is attested,not guaranteed.')
    if data:
        def source():
            from pilot_benchmark import verified_longrun_source
            result=verified_longrun_source(data['backend']['image_id'])
            if result['source_commit']!=data['source_commit'] or result['source_tree']!=data['source_tree']:raise ValueError('Approved source revision/tree mismatch')
            for role in ['backend','postgres']:
                if call(['docker','image','inspect','--format','{{.Id}}',data[role]['image_id']])!=data[role]['image_id']:raise ValueError('Local immutable image missing')
            return {'commit':result['source_commit'],'tree':result['source_tree'],'backend_source_verified':True}
        check('source_image_identity',source,'Use the clean reviewed source and exact scanned local images; do not substitute tags or dirty source.')
    if probe and data and all(r['status']=='PASS' for r in rows):check('kernel_runtime_enforcement',lambda:runtime_probes(data['backend']['image_id']),'Kernel must enforce actual CPU/memory limits. Probe OOM is intentional and isolated; never disable quotas.')
    elif not probe:rows.append({'check':'kernel_runtime_enforcement','status':'BLOCKED','remediation':'Explicit --probe-runtime is required for execution; inspection alone cannot qualify the host.'})
    return {'status':'PASS' if rows and all(r['status']=='PASS' for r in rows) else 'BLOCKED','phase':phase,'checks':rows,'six_hour_executed':False,'lifetime_scope':'Lease is an operator attestation,not a guarantee. Actual measured elapsed time and every runtime proof remain mandatory.','workload':{'devices':data.get('devices',1000) if data else None,'pops':40,'threads':8,'pool':10,'backend_cpu':2,'backend_mib':768,'postgres_cpu':2,'postgres_mib':1024,'max_seconds':15}}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--inputs',required=True,type=Path);p.add_argument('--evidence',required=True,type=Path);p.add_argument('--phase',choices=HOURS,required=True);p.add_argument('--probe-runtime',action='store_true');p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    result=preflight(a.inputs,a.evidence,a.phase,probe=a.probe_runtime);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));raise SystemExit(0 if result['status']=='PASS' else 2)
