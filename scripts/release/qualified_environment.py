"""Read-only proof of enforced limits. No host configuration or daemon changes."""
import json

LIMITS = {'backend': (2, 768 * 1024**2), 'postgres': (2, 1024 * 1024**2)}


def controller_read(args, *, text=True, timeout=30):
    # Reuse the existing bounded, no-shell diagnostic command runner.
    from pilot_benchmark import command
    return command(args, timeout=timeout).stdout


def require_host(host):
    if host.get('cgroup_version') != '2' or host.get('cgroup_driver') not in {'systemd', 'cgroupfs'} or type(host.get('cpus')) is not int or host['cpus'] < 4:
        raise ValueError('Qualified executor requires enforced cgroup v2 limits and at least four CPUs')


def require_storage_mount(filesystem, options):
    """Inspect only. Never remount a host or assume a virtual disk is protected."""
    if filesystem!='ext4' or not isinstance(options,str) or not options:
        raise ValueError('Observed writable persistent ext4 mount and options required')
    flags=set(options.split(','))
    unsafe=flags&{'ro','nobarrier','barrier=0','barriers=0','noload','norecovery'}
    if unsafe:
        raise ValueError('Storage qualification blocked by mount options '+','.join(sorted(unsafe))+
            '; use an isolated ext4 mount with journal recovery and write barriers enabled. '
            'No verified battery-backed/flush-ordering exception is implemented; never remount an existing host automatically.')
    if 'rw' not in flags:
        raise ValueError('Writable ext4 mount not verified')
    return {'filesystem':filesystem,'options':options,'write_barriers_not_explicitly_disabled':True,
            'physical_flush_guarantees':'Still require operator/storage-provider evidence; mount flags alone do not prove crash safety'}


def validate(proof):
    require_host(proof.get('host', {}))
    for role, (cpus, memory) in LIMITS.items():
        row = proof.get('containers', {}).get(role, {})
        quota = str(row.get('cpu_max', '')).split()
        if len(quota) != 2 or not all(x.isdecimal() for x in quota) or int(quota[1]) <= 0 or int(quota[0]) != cpus * int(quota[1]):
            raise ValueError('Actual two-CPU cgroup quota required for '+role)
        if str(row.get('memory_max')) != str(memory) or row.get('configured_memory') != memory or row.get('configured_nanocpus') != cpus * 10**9:
            raise ValueError('Actual cgroup and Docker memory/CPU configuration must agree for '+role)
    return True


def read_host(run=None):
    run = run or controller_read
    info = json.loads(run(['docker','info','--format','{{json .}}'], text=True, timeout=30))
    return {'cgroup_version':info.get('CgroupVersion'),'cgroup_driver':info.get('CgroupDriver'),'cpus':info.get('NCPU'),'storage_driver':info.get('Driver')}


def inspect_container(name, run=None):
    run = run or controller_read
    config = json.loads(run(['docker','inspect','--format','{{json .HostConfig}}',name],text=True,timeout=30))
    cpu = run(['docker','exec',name,'cat','/sys/fs/cgroup/cpu.max'],text=True,timeout=30).strip()
    memory = run(['docker','exec',name,'cat','/sys/fs/cgroup/memory.max'],text=True,timeout=30).strip()
    return {'configured_nanocpus':config['NanoCpus'],'configured_memory':config['Memory'],'cpu_max':cpu,'memory_max':memory}


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',type=Path)
    parser.add_argument('--evidence',type=Path)
    parser.add_argument('--phase',choices=('original','combined','matched','six-hour'),default='six-hour')
    parser.add_argument('--probe-runtime',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.inputs:
        if not args.evidence or not args.output:parser.error('--evidence and --output required with --inputs')
        from qualification_preflight import preflight
        result=preflight(args.inputs,args.evidence,args.phase,probe=args.probe_runtime)
        with args.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
        print(json.dumps(result));raise SystemExit(0 if result['status']=='PASS' else 2)
    host = read_host()
    try:
        require_host(host)
    except ValueError as error:
        print(json.dumps({'status':'BLOCKED','host':host,'reason':str(error),'six_hour_test_executed':False}))
        raise SystemExit(2)
    print(json.dumps({'status':'HOST_PREREQUISITES_ONLY','host':host,'six_hour_test_executed':False,'remaining':'Exact-source scanned images, actual ext4 volumes and runtime container proof required'}))
