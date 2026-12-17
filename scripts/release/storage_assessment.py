"""Bounded disposable-file storage assessment, never release qualification.

Default is read-only. --execute requires explicit isolated-test authorization.
No device formatting, raw-device writes, host tuning or production access.
"""
import argparse
import json
import math
import os
from pathlib import Path
import random
import shutil
import stat
import statistics
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from qualified_environment import read_host, require_host, require_storage_mount


def latency(values):
    ordered=sorted(values)
    if not ordered:
        raise ValueError('Complete nonempty latency measurements required')
    return {'count':len(values),'min_ms':ordered[0],
            'median_ms':statistics.median(ordered),
            'p95_ms':ordered[math.ceil(.95*len(ordered))-1],
            'p99_ms':ordered[math.ceil(.99*len(ordered))-1],
            'max_ms':ordered[-1],'all_ms':values}


def inspect(path):
    path=Path(path)
    info=path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:
        raise ValueError('Existing private owned0700 assessment directory required')
    if any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('Symlinked assessment paths are not allowed')
    host=read_host()
    try:require_host(host)
    except ValueError as error:
        raise ValueError(str(error)+'; observed '+json.dumps(host,sort_keys=True)) from None
    result=subprocess.run(['findmnt','--json','--target',str(path),'--output',
        'TARGET,SOURCE,FSTYPE,OPTIONS,MAJ:MIN'],capture_output=True,text=True,check=True,timeout=10)
    mount=json.loads(result.stdout)['filesystems']
    if len(mount)!=1:
        raise ValueError('Writable persistentext4 required; no overlay/tmpfs/VFS substitute')
    try:require_storage_mount(mount[0]['fstype'],mount[0]['options'])
    except ValueError as error:
        raise ValueError(str(error)+'; observed mount '+json.dumps(mount[0],sort_keys=True)) from None
    free=shutil.disk_usage(path).free
    if free<80*1024**3:
        raise ValueError('At least80GiB free persistentext4 storage required')
    devices=subprocess.run(['lsblk','--json','--bytes','--output',
        'NAME,PATH,TYPE,ROTA,SIZE,FSTYPE,MOUNTPOINTS,MODEL,MAJ:MIN'],
        capture_output=True,text=True,check=True,timeout=10)
    return {'host':host,'mount':mount[0],'free_bytes':free,'total_bytes':shutil.disk_usage(path).total,'block_devices':json.loads(devices.stdout),
            'scope':'Kernel-reported devices; virtual/nonrotational does not prove physicalNVMe or flush/power-loss guarantees'}


def assess(path, *, execute=False, authorization_reference=None):
    report={'purpose':'ISOLATED STORAGE DIAGNOSTIC ONLY','qualification':False,
            'at':datetime.now(timezone.utc).isoformat(),'executed':False}
    try:
        report['environment']=inspect(path)
    except (ValueError,OSError,subprocess.SubprocessError,KeyError) as error:
        report.update(status='BLOCKED',reason=str(error),remediation=
            'Use an isolatedUbuntu24VM with4+availableCPUs,enforcedcgroupv2,persistentext4 and80GiBfree; provide a private0700 directory. Do not bypass preflight.')
        return report
    report['status']='PLAN ONLY'
    report['plan']={'samples':64,'payload_bytes':4096,'operations':
        ['create private file','write payload','file fsync','link private delivery',
         'directory fsync','unlink both owned names','directory fsync'],
        'scope':'One disposable owned directory; all64samples retained, not a saturation benchmark or durability certification'}
    if not execute:
        return report
    if not authorization_reference or not authorization_reference.strip():
        raise ValueError('Explicit isolated-test authorization reference required')
    report['authorization_reference']=authorization_reference
    values={k:[] for k in ('write','file_fsync','publish_directory_fsync','remove_directory_fsync')}
    rng=random.Random(140)
    # Never open a raw device or an existing application file.
    failure=None
    try:
        with tempfile.TemporaryDirectory(prefix='noc140e-storage-',dir=path) as owned:
            directory=Path(owned);directory.chmod(0o700)
            dfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
            try:
                for n in range(64):
                    source=directory/('writing-'+str(n));target=directory/('delivery-'+str(n))
                    fd=os.open(source,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                    try:
                        payload=rng.randbytes(4096)
                        start=time.perf_counter_ns();written=os.write(fd,payload)
                        if written!=len(payload):raise OSError('Incomplete assessment write')
                        values['write'].append((time.perf_counter_ns()-start)/1e6)
                        start=time.perf_counter_ns();os.fsync(fd)
                        values['file_fsync'].append((time.perf_counter_ns()-start)/1e6)
                    finally:os.close(fd)
                    os.link(source,target)
                    start=time.perf_counter_ns();os.fsync(dfd)
                    values['publish_directory_fsync'].append((time.perf_counter_ns()-start)/1e6)
                    source.unlink();target.unlink()
                    start=time.perf_counter_ns();os.fsync(dfd)
                    values['remove_directory_fsync'].append((time.perf_counter_ns()-start)/1e6)
            finally:os.close(dfd)
    except OSError as error:
        failure=type(error).__name__
    report.update(status='FAILED; partial measurements retained' if failure else 'MEASURED; NOT QUALIFIED',
                  executed=True,failure_type=failure,
                  latency={k:latency(v) if v else None for k,v in values.items()})
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--authorization-reference')
    args=parser.parse_args()
    result=assess(args.directory,execute=args.execute,authorization_reference=args.authorization_reference)
    fd=os.open(args.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({'status':result['status'],'executed':result['executed'],'output':str(args.output)}))
    raise SystemExit(2 if result['status']=='BLOCKED' or result.get('failure_type') else 0)
