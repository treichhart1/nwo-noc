"""Bounded readiness smoke only; never performance/retained-history acceptance."""
import argparse
import json
import os
import re
from pathlib import Path
import time
import uuid
from pilot_benchmark import command
from runner_runtime import readable_fixture,check_readable


def smoke(backend,postgres,output,run=command):
    if not all(re.fullmatch(r'sha256:[a-f0-9]{64}',x) for x in (backend,postgres)):
        raise ValueError('Immutable image IDs required for smoke')
    prefix='noc-storage-smoke-'+uuid.uuid4().hex[:12]
    names=[];volume=None;owned_volumes=[];started=time.monotonic()
    report={'purpose':'READINESS SMOKE ONLY; NO PERFORMANCE QUALIFICATION','status':'FAIL','production_authorized':False}
    output.parent.mkdir(parents=True,exist_ok=True)
    stderr_path=output.with_suffix('.smoke.stderr.log')
    if any(p.exists() or p.is_symlink() for p in (output,stderr_path)):raise ValueError('Fresh smoke evidence file required')
    execute=run
    stderr_stream=open(stderr_path,'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600))
    def run(args, *, check=True, timeout=30):
        result=execute(args,check=False,timeout=timeout)
        if result.returncode and check:
            stderr_stream.write(result.stderr.replace('synthetic-ci-only','[REDACTED]'));stderr_stream.flush()
            raise RuntimeError('Smoke command failed; protected stderr retained')
        return result
    report['phase']='fixture_readability'
    try:
        with readable_fixture(Path(__file__).with_name('storage_polling_fixture.py')) as files:
            report['fixture']=check_readable(backend,files,run)
        report['last_completed_phase']='fixture_readability';report['phase']='database_initialization'
        volume=prefix+'-data'
        if run(['docker','volume','inspect',volume],check=False,timeout=10).returncode==0:raise ValueError('Existing smoke volume refused')
        run(['docker','volume','create',volume],timeout=30);owned_volumes.append(volume)
        # Same memory/CPU caps, disposable fixture credentials only. No host ports.
        uid=run(['docker','run','--rm','--network','none','--entrypoint','id',postgres,'-u','postgres'],timeout=10).stdout.strip()
        if not uid.isdecimal():raise ValueError('PostgreSQL fixture UID unavailable')
        run(['docker','run','--rm','--network','none','--read-only','--user','0:0',
             '--cap-drop','ALL','--cap-add','CHOWN','--mount',f'type=volume,src={volume},dst=/var/lib/postgresql/data',
             '--entrypoint','chown',postgres,uid+':'+uid,'/var/lib/postgresql/data'],timeout=15)
        name=prefix+'-db';names.append(name)
        run(['docker','run','-d','--name',name,'--network','none','--user',uid+':'+uid,
             '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','2','--memory','1g',
             '--tmpfs',f'/var/run/postgresql:rw,uid={uid},gid={uid},mode=700,size=16m',
             '--mount',f'type=volume,src={volume},dst=/var/lib/postgresql/data',
             '-e','POSTGRES_USER=synthetic','-e','POSTGRES_PASSWORD=synthetic-ci-only',
             '-e','POSTGRES_DB=nwo_noc',postgres],timeout=30)
        report['phase']='database_readiness'
        for _ in range(30):
            if run(['docker','exec',name,'pg_isready','-h','127.0.0.1','-U','synthetic','-d','nwo_noc'],check=False,timeout=5).returncode==0:break
            time.sleep(1)
        else:raise RuntimeError('Smoke database readiness deadline exceeded')
        report['last_completed_phase']='database_readiness';report['phase']='database_transaction'
        value=run(['docker','exec',name,'psql','-U','synthetic','-d','nwo_noc','-At','-c',
            "SELECT current_setting('fsync'),current_setting('synchronous_commit'),current_setting('full_page_writes')"],timeout=10).stdout.strip()
        if value!='on|on|on':raise ValueError('Smoke durability settings changed')
        run(['docker','exec',name,'psql','-U','synthetic','-d','nwo_noc','-v','ON_ERROR_STOP=1','-c',
             'BEGIN; CREATE TABLE smoke_integrity (id integer PRIMARY KEY); INSERT INTO smoke_integrity VALUES (1); COMMIT; SELECT count(*) FROM smoke_integrity;'],timeout=15)
        report['last_completed_phase']='database_transaction';report['phase']='resource_enforcement'
        proof=run(['docker','exec',name,'cat','/sys/fs/cgroup/memory.max'],timeout=5).stdout.strip()
        if proof!='1073741824':raise ValueError('Smoke PostgreSQL memory enforcement missing')
        cpu=run(['docker','exec',name,'cat','/sys/fs/cgroup/cpu.max'],timeout=5).stdout.split()
        if len(cpu)!=2 or not all(x.isdecimal() for x in cpu) or int(cpu[1])<=0 or int(cpu[0])!=2*int(cpu[1]):raise ValueError('Smoke PostgreSQL CPU enforcement missing')
        report['last_completed_phase']='resource_enforcement';report['phase']='filesystem_probe'
        probe=prefix+'-fsync';names.append(probe)
        code="import os,tempfile; from pathlib import Path; assert Path('/sys/fs/cgroup/memory.max').read_text().strip()=='805306368'; q=Path('/sys/fs/cgroup/cpu.max').read_text().split(); assert int(q[0])==2*int(q[1]); d=tempfile.mkdtemp(dir='/probe'); p=d+'/probe'; f=open(p,'wb'); f.write(b'x'*4096); f.flush(); os.fsync(f.fileno()); f.close(); fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY); os.fsync(fd); os.unlink(p); os.fsync(fd); os.close(fd); os.rmdir(d); print('SMOKE FSYNC PASS')"
        # Separate small disposable volume with default image UID ownership.
        spool=prefix+'-spool'
        if run(['docker','volume','inspect',spool],check=False,timeout=10).returncode==0:raise ValueError('Existing smoke spool refused')
        run(['docker','volume','create',spool],timeout=10);owned_volumes.append(spool)
        run(['docker','run','--rm','--network','none','--read-only','--user','0:0','--cap-drop','ALL','--cap-add','CHOWN',
             '--mount',f'type=volume,src={spool},dst=/probe','--entrypoint','python',backend,'-c',
             "import os; os.chmod('/probe',0o700); os.chown('/probe',10001,10001)"],timeout=15)
        run(['docker','run','--name',probe,'--network','none','--read-only','--cap-drop','ALL',
             '--security-opt','no-new-privileges','--cpus','2','--memory','768m',
             '--mount',f'type=volume,src={spool},dst=/probe','--entrypoint','python',backend,'-c',code],timeout=30)
        report['last_completed_phase']='filesystem_probe'
        report['status']='PASS'
    except BaseException as error:
        report['failure_type']=type(error).__name__;report['failure_phase']=report['phase']
        raise
    finally:
        report['phase']='cleanup'
        errors=[]
        for name in names:
            try:
                result=run(['docker','rm','-f',name],check=False,timeout=10)
                if result.returncode:errors.append('Owned container cleanup failed')
            except Exception as error:errors.append(type(error).__name__)
        for name in reversed(owned_volumes):
            if name:
                try:
                    result=run(['docker','volume','rm',name],check=False,timeout=10)
                    if result.returncode:errors.append('Owned volume cleanup failed')
                except Exception as error:errors.append(type(error).__name__)
        stderr_stream.close()
        report['stderr_file']=stderr_path.name
        report['cleanup_errors']=errors
        if errors:report['status']='FAIL'
        report['elapsed_seconds']=round(time.monotonic()-started,3)
        with open(output,'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600)) as stream:json.dump(report,stream,indent=2)
    if report['status']!='PASS':raise RuntimeError('Smoke cleanup failed; inspect retained report')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',required=True);p.add_argument('--postgres',required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    if not a.execute:print(json.dumps({'status':'PLAN ONLY','host_changes':False,'scope':'Readability, disposable database commit and file/directory fsync; not benchmark acceptance'}))
    else:print(json.dumps(smoke(a.backend,a.postgres,a.output)))
