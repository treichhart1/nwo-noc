"""Synthetic two-host recovery acceptance; never an operational restore command."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/host'))
from artifacts import verify_signature
from policy import safe_members, file_hash


def run(argv, *, data=None, output=None, check=True, operation_label=None):
    p = subprocess.run([str(v) for v in argv], input=data, stdout=output or subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=1800)
    if check and p.returncode:
        from pilot_diagnostics import command_failure
        detail=command_failure((p.stdout or b'').decode(errors='replace'),(p.stderr or b'').decode(errors='replace'),p.returncode)
        verification=verification_failure_summary(p.stdout or b'')
        if verification is not None:detail={'verification':verification,**detail}
        label=operation_label if operation_label in ('redis_runtime_identity','redis_baseline_probe','redis_corrected_probe','redis_volume_restore') else 'controlled_recovery_command'
        raise RuntimeError('Disposable recovery operation failed: '+str(argv[0])+' / '+label+' / '+json.dumps(detail))
    return p


def save_recovery_images(identities, stream):
    """Transport every immutable config explicitly; aliases never authorize installation."""
    import re
    ids=sorted(set(identities))
    if not ids or not all(isinstance(value,str) and re.fullmatch(r'sha256:[a-f0-9]{64}',value) for value in ids):
        raise ValueError('Invalid recovery image identities')
    tags=[]
    for identity in ids:
        tag='noc119-recovery:sha256-'+identity.split(':',1)[1]
        run(['docker','tag',identity,tag])
        observed=run(['docker','image','inspect','--format','{{.Id}}',tag]).stdout.decode().strip()
        if observed!=identity:raise ValueError('Recovery image alias changed identity')
        tags.append(tag)
    run(['docker','save',*tags],output=stream)


def image_transport_contract(archive, expected, available):
    """Verify portable config/index identities and all declared files, never equate them."""
    import re
    expected=set(expected);available=set(available)
    pattern=r'sha256:[a-f0-9]{64}'
    if not expected or not all(isinstance(v,str) and re.fullmatch(pattern,v) for v in expected|available):
        raise ValueError('Invalid loaded image identity inventory')
    with tarfile.open(archive) as tar:
        members=tar.getmembers()
        if len(members)>100000:raise ValueError('Image archive member limit exceeded')
        names={m.name:m for m in members}
        if len(names)!=len(members):raise ValueError('Duplicate image archive members')
        def read(name):
            item=names.get(name)
            if item is None or not item.isfile() or item.size>4*1024**2:raise ValueError('Image metadata unavailable or oversized')
            return tar.extractfile(item).read()
        def digest_json(digest):
            if not isinstance(digest,str) or not re.fullmatch(pattern,digest):raise ValueError('Invalid OCI digest')
            suffix=digest.split(':')[1]
            name='blobs/sha256/'+suffix if 'blobs/sha256/'+suffix in names else suffix+'.json'
            raw=read(name)
            if 'sha256:'+hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Image metadata digest mismatch')
            value=json.loads(raw)
            if not isinstance(value,dict):raise ValueError('Image metadata must be an object')
            return value
        body=json.loads(read('manifest.json'))
        if not isinstance(body,list) or not body or len(body)>64:raise ValueError('Invalid image archive inventory')
        configs=set();missing_files=set();layer_count=0
        for row in body:
            value=row.get('Config') if isinstance(row,dict) else None
            match=re.fullmatch(r'(?:blobs/sha256/)?([a-f0-9]{64})(?:[.]json)?',value) if isinstance(value,str) else None
            if not match:raise ValueError('Invalid image config identity')
            config='sha256:'+match.group(1);configs.add(config)
            paths=[value]+row.get('Layers',[])
            if not all(isinstance(path,str) for path in paths):raise ValueError('Invalid layer inventory')
            layer_count+=len(paths)-1
            for path in paths:
                item=names.get(path)
                if item is None or not item.isfile():missing_files.add(path)
            if value not in missing_files:digest_json(config)
        cache={};visiting=set()
        def resolve(digest):
            if digest in cache:return cache[digest]
            if digest in visiting or len(cache)+len(visiting)>=256:raise ValueError('Cyclic or excessive OCI graph')
            visiting.add(digest);value=digest_json(digest)
            if digest in configs:
                if value.get('os')!='linux' or value.get('architecture')!='amd64':raise ValueError('Unsupported image config platform')
                result={digest}
            elif value.get('schemaVersion')==2 and isinstance(value.get('manifests'),list):
                result=set()
                for descriptor in value['manifests']:
                    platform=descriptor.get('platform',{})
                    nested=descriptor.get('mediaType','').endswith(('image.index.v1+json','manifest.list.v2+json'))
                    if nested or (platform.get('os')=='linux' and platform.get('architecture')=='amd64'):
                        result.update(resolve(descriptor.get('digest')))
                if not result:raise ValueError('No approved linux/amd64 image in OCI index')
            elif value.get('schemaVersion')==2 and isinstance(value.get('config'),dict):
                config=value['config'].get('digest');configuration=digest_json(config)
                if config not in configs or configuration.get('os')!='linux' or configuration.get('architecture')!='amd64':
                    raise ValueError('OCI runtime config/platform not in archive inventory')
                for layer in value.get('layers',[]):
                    digest_value=layer.get('digest')
                    if not isinstance(digest_value,str) or not re.fullmatch(pattern,digest_value):raise ValueError('Invalid OCI layer digest')
                    name='blobs/sha256/'+digest_value.split(':')[1]
                    if name not in names or not names[name].isfile():missing_files.add(name)
                result={config}
            else:raise ValueError('Unsupported OCI image identity graph')
            visiting.remove(digest);cache[digest]=result;return result
        bindings={};missing_ids=[]
        for identity in sorted(expected):
            suffix=identity.split(':')[1]
            if 'blobs/sha256/'+suffix not in names and suffix+'.json' not in names:missing_ids.append(identity)
            elif identity in configs and any(path.endswith(suffix) or path==suffix+'.json' for path in missing_files):missing_ids.append(identity)
            else:bindings[identity]=sorted(resolve(identity))
    return {'expected_image_ids':sorted(expected),'archive_image_ids':sorted(bindings),
            'archive_config_ids':sorted(configs),'verified_oci_config_bindings':bindings,
            'missing_archive_image_ids':missing_ids,'missing_loaded_image_ids':sorted(expected-available),
            'missing_archive_file_count':len(missing_files),'archive_layer_references':layer_count,
            'all_archive_files_present':not missing_files,
            'all_present':not missing_ids and expected<=available and not missing_files}


def export_checkpoint(work, clone, approved, identity, backup, password, compose, state, tested_images, extra_images=()):
    folder = work / 'recovery-export'
    folder.mkdir(mode=0o700)
    shutil.copy2(backup, folder / 'backup.age')
    shutil.copy2(backup.with_suffix('.age.json'), folder / 'backup-metadata.json')
    shutil.copy2(identity, folder / 'backup.key')
    shutil.copy2(approved, folder / 'approval.json')
    # Test-side credentials are never installed in runtime.env or uploaded as CI artifacts.
    (folder / 'synthetic-auth.json').write_text(json.dumps({'username': 'admin', 'password': password}))
    images = json.loads((Path('/opt/nwo-noc/releases') / json.loads(approved.read_text())['commit'] / 'release.json').read_text())['approval']['images']
    with (folder / 'images.tar').open('xb') as stream:
        runtime_ids=set(tested_images)|{run(['docker','image','inspect','--format','{{.Id}}',ref]).stdout.decode().strip() for ref in images.values()}
        extra_ids={run(['docker','image','inspect','--format','{{.Id}}',ref]).stdout.decode().strip() for ref in extra_images}
        ids=runtime_ids|extra_ids
        save_recovery_images(ids,stream)
    # Shared clones have access to alternate objects but do not retain the
    # non-ancestor audit refs unless explicitly fetched before offline export.
    run(['git','-c',f'safe.directory={clone}','-c',f'safe.directory={ROOT}','-c',f'safe.directory={ROOT / ".git"}',
         '-C',clone,'fetch','--quiet',ROOT,'+refs/*:refs/noc119-audit/*'])
    run(['git', '-c', f'safe.directory={clone}', '-C', clone, 'bundle', 'create', folder / 'source.bundle', '--all'])
    key = work / 'identities/recovery-signing.key'
    run(['openssl', 'genpkey', '-algorithm', 'ED25519', '-out', key])
    run(['openssl', 'pkey', '-in', key, '-pubout', '-out', folder / 'trusted-public.pem'])
    run(['openssl','pkeyutl','-sign','-inkey',key,'-rawin','-in',folder/'approval.json','-out',folder/'approval.json.sig'])
    manifest = {'format': 1, 'purpose': 'isolated-recovery-test', 'source_machine_id': Path('/etc/machine-id').read_text().strip(),
                'source_boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                'release_commit': json.loads(approved.read_text())['commit'], 'images': images, 'tested_runtime_image_ids':sorted(runtime_ids), 'transport_image_ids':sorted(ids),
                'files': {name: file_hash(folder / name) for name in ('backup.age', 'backup-metadata.json', 'backup.key', 'approval.json', 'approval.json.sig', 'source.bundle', 'images.tar', 'synthetic-auth.json')}}
    (folder / 'recovery.json').write_text(json.dumps(manifest))
    run(['openssl', 'pkeyutl', '-sign', '-inkey', key, '-rawin', '-in', folder / 'recovery.json', '-out', folder / 'recovery.json.sig'])
    from release_trust import fingerprint
    (work / 'independent-trust-fingerprint').write_text(fingerprint((folder / 'trusted-public.pem').read_bytes()))
    for f in folder.iterdir():
        f.chmod(0o600)
    key.chmod(0o600)
    (work / 'independent-trust-fingerprint').chmod(0o600)
    print(json.dumps({'checkpoint': 'signed synthetic recovery package prepared', 'production_signature': False, 'private_signing_key_exported': False}), flush=True)


def validate(folder, expected):
    from release_trust import fingerprint
    public = (folder / 'trusted-public.pem').read_bytes()
    if fingerprint(public) != expected:
        raise ValueError('Independent recovery fingerprint mismatch')
    raw = (folder / 'recovery.json').read_bytes()
    verify_signature(raw, (folder / 'recovery.json.sig').read_bytes(), public)
    manifest = json.loads(raw)
    if manifest.get('format') != 1 or manifest.get('purpose') != 'isolated-recovery-test':
        raise ValueError('Explicit isolated recovery test contract required')
    required = {'backup.age', 'backup-metadata.json', 'backup.key', 'approval.json', 'approval.json.sig', 'source.bundle', 'images.tar', 'synthetic-auth.json'}
    if set(manifest.get('files', {})) != required:
        raise ValueError('Incomplete recovery artifacts')
    for name, digest in manifest['files'].items():
        if (folder / name).is_symlink() or file_hash(folder / name) != digest:
            raise ValueError('Recovery artifact integrity mismatch')
    verify_signature((folder/'approval.json').read_bytes(),(folder/'approval.json.sig').read_bytes(),public)
    return manifest


def unpack_transport(archive, destination):
    """Extract only a bounded, exact flat test transport; never trust tar paths."""
    allowed={'backup.age','backup-metadata.json','backup.key','approval.json','approval.json.sig','source.bundle','images.tar','synthetic-auth.json','trusted-public.pem','recovery.json','recovery.json.sig'}
    with tarfile.open(archive) as tar:
        members=[];names=[];size=0
        for m in tar:
            if m.name=='.' and m.isdir():continue
            name=m.name.removeprefix('./');size+=m.size
            if name not in allowed or name in names or not m.isfile() or m.size<0 or size>6*1024**3 or m.name not in(name,'./'+name):
                raise ValueError('Unsafe or incomplete test recovery transport')
            members.append(m);names.append(name)
        if set(names)!=allowed:
            raise ValueError('Unsafe or incomplete test recovery transport')
        destination=Path(destination);destination.mkdir(mode=0o700,exist_ok=False)
        for m,name in zip(members,names):
            with tar.extractfile(m) as src,(destination/name).open('xb') as out:
                (destination/name).chmod(0o600);shutil.copyfileobj(src,out)


@contextmanager
def restoration_guard(host):
    """Retain recovery state and block future starts if a new-host restore fails."""
    from manager import write_json
    write_json(host.guard,{'phase':'independent-restoration-in-progress'})
    try:
        yield
    except BaseException:
        write_json(host.guard,{'phase':'independent-restoration-failed','recovery':'preserve all state and investigate; no automatic overwrite'})
        try:
            state=host.state()
            host.compose(host.opt/'releases'/state['commit'],state,'stop','frontend','planning-worker','worker','backend',check=False)
        except Exception:
            pass  # Original restore error still propagates; guard remains and data is retained.
        raise



def verification_failure_summary(raw):
    """Export only static verification names/status counts, never diagnostic values."""
    try:value=json.loads(raw)
    except (ValueError,TypeError):return None
    if not isinstance(value,dict) or not isinstance(value.get('checks'),list) or len(value['checks'])>1024:return None
    known={'ubuntu24_04_amd64_root','installation_state','installation_state_ready','recovery_gate',
           'private_configuration','file_permissions_and_storage','approved_source_inventory','compose_configuration',
           'healthy_services_private_bindings_internal_network_bounded_logs','postgres_connectivity_migration_head_least_privilege',
           'worker_heartbeat','nginx_configuration','frontend_backend_and_security_headers','candidate_internal_frontend_health',
           'systemd_service','unprivileged_ingress_service','journald','encrypted_backup_configuration',
           'live_integrations_public_status_and_external_delivery','systemd_and_boot'}
    failed=[];passed=0;unknown=0
    for row in value['checks']:
        if not isinstance(row,dict):continue
        name=row.get('check');status=row.get('status')
        if isinstance(name,str) and name in known:
            if status=='FAILED':failed.append(name)
            elif status=='PASSED':passed+=1
        elif status=='FAILED':unknown+=1
    return {'failed_checks':sorted(set(failed)),'passed_checks':passed,'unknown_failed_checks':unknown}


def restore_state_metadata(members,configuration,data):
    """Restore signed private roots as well as children; validate the full plan first."""
    plan=[]
    for member in members:
        name=member.name.rstrip('/')
        if name=='configuration':destination=Path(configuration);root=True
        elif name.startswith('configuration/'):destination=Path(configuration)/name.removeprefix('configuration/');root=False
        elif name=='data':destination=Path(data);root=True
        elif name.startswith('data/'):destination=Path(data)/name.removeprefix('data/');root=False
        else:continue
        if Path(name).is_absolute() or '..' in Path(name).parts or destination.is_symlink() or not(member.isfile() or member.isdir()):
            raise ValueError('Unsafe recovered state metadata path')
        if member.uid not in (0,101,10001) or member.gid not in (0,101,10001):raise ValueError('Unexpected recovered owner')
        if root and (not member.isdir() or member.uid!=0 or member.gid!=0 or member.mode&0o7777!=0o700):
            raise ValueError('Signed private root metadata must remain root-owned0700')
        plan.append((destination,member))
    for destination,member in plan:
        os.chown(destination,member.uid,member.gid);destination.chmod(member.mode&0o777)


def restore_release_modes(members, release):
    """Restore reviewed code traversal after data-filter extraction; retain private metadata."""
    for member in members:
        if member.name != 'release' and not member.name.startswith('release/'):
            continue
        if member.uid != 0 or member.gid != 0 or member.mode & 0o022:
            raise ValueError('Unsafe recovered release ownership or permissions')
        relative=Path(member.name).relative_to('release')
        destination=Path(release)/relative
        if destination.is_symlink() or not (member.isfile() or member.isdir()):
            raise ValueError('Unsafe recovered release entry')
        destination.chmod(member.mode & 0o777)



def authentication_request(auth):
    """Use the existing OAuth2 form contract; no new customer/session platform."""
    from urllib.parse import urlencode
    from urllib.request import Request
    return Request('https://localhost:18090/api/auth/login',data=urlencode(auth).encode(),
                   headers={'Content-Type':'application/x-www-form-urlencoded'})



REDIS_UID=999
REDIS_GID=1000


def redis_restore_members(archive):
    """Pinned Redis7 Alpine uses999:1000; never accept arbitrary saved owners."""
    members=safe_members(archive)
    for member in members:
        if not (member.name=='redis' or member.name.startswith('redis/')) or member.uid not in (0,REDIS_UID) or member.gid not in (0,REDIS_GID):
            raise ValueError('Unsafe Redis archive ownership or path')
    return members


def redis_restore_probe_programs(program):
    """Actual restricted-capability A/B uses tmpfs, never the restoration volume."""
    fixed='os.chown(dest,0,0);dest.chmod(m.mode&0o777);os.chown(dest,m.uid,m.gid)'
    if not isinstance(program,str) or program.count(fixed)!=1:
        raise ValueError('Reviewed Redis metadata sequence required')
    legacy=program.replace(fixed,"os.chown(dest,m.uid,m.gid);probe_stage='chmod_after_foreign_chown';dest.chmod(m.mode&0o777)")
    capability_check=chr(10).join((
        'from pathlib import Path',
        "effective=int(next(line.split(':',1)[1].strip() for line in Path('/proc/self/status').read_text().splitlines() if line.startswith('CapEff:')),16)",
        "assert effective==3, 'Exact CHOWN and DAC_OVERRIDE capability set required'"))
    baseline=chr(10).join((capability_check,'import json',"probe_stage='before_metadata'",'try:',
        ' exec('+repr(legacy)+')','except PermissionError:',
        " assert probe_stage=='chmod_after_foreign_chown', 'Unrelated permission error is not reproduction'",
        " print(json.dumps({'permission_denial_reproduced':True,'effective_capabilities':effective}))",
        "else: raise AssertionError('Unfixed ownership ordering did not reproduce denial')"))
    verification="""
# NOC119_REDIS_METADATA_VERIFICATION
import hashlib,json,stat
count=0
with tarfile.open('/backup.tar') as proof:
 for member in proof.getmembers():
  destination=Path('/volume')/('/'.join(Path(member.name).parts[1:]))
  observed=destination.stat()
  assert (observed.st_uid,observed.st_gid)==(member.uid,member.gid)
  assert stat.S_IMODE(observed.st_mode)==member.mode&0o777
  if member.isfile():
   with proof.extractfile(member) as source,destination.open('rb') as restored:
    assert hashlib.file_digest(source,'sha256').digest()==hashlib.file_digest(restored,'sha256').digest()
  count+=1
assert count>0
print(json.dumps({'restricted_restore_verified':True,'effective_capabilities':effective,'members':count}))
"""
    return {'baseline':baseline,'corrected':chr(10).join((capability_check,program,verification))}


def restore(folder, expected):
    """Only on an empty independent VM, using explicitly synthetic signed artifacts."""
    if os.geteuid() != 0 or Path('/.dockerenv').exists() or not Path('/run/systemd/system').is_dir():
        raise RuntimeError('Independent root systemd VM required')
    if any(Path(p).exists() for p in ('/opt/nwo-noc', '/etc/nwo-noc', '/var/lib/nwo-noc')):
        raise RuntimeError('Existing installation retained; restore refuses overwrites')
    manifest = validate(folder, expected)
    if Path('/etc/machine-id').read_text().strip() == manifest['source_machine_id']:
        raise RuntimeError('Recovery host is not independent')
    tests = []
    def passed(name, condition=True):
        if not condition:
            raise AssertionError(name)
        tests.append(name)
        print(json.dumps({'check': name, 'status': 'PASS'}), flush=True)
    passed('signed_artifacts_and_independent_key')
    passed('independent_machine_and_kernel_boot', Path('/proc/sys/kernel/random/boot_id').read_text().strip() != manifest['source_boot_id'])
    with tempfile.TemporaryDirectory(prefix='noc119-private-restore-') as temp:
        temp = Path(temp)
        wrong = temp / 'wrong.key'
        run(['age-keygen', '-o', wrong])
        for key in (wrong, temp / 'missing.key'):
            passed('incorrect_or_missing_key_rejected', run(['age', '-d', '-i', key, folder / 'backup.age'], check=False).returncode != 0)
        good = folder / 'backup.age'
        damaged = folder / 'damaged.age'
        with damaged.open('wb') as out, good.open('rb') as src:
            shutil.copyfileobj(src, out)
        with damaged.open('r+b') as stream:
            first = stream.read(1); stream.seek(0); stream.write(bytes([first[0] ^ 1]))
        held = folder / 'backup.age.held'
        good.rename(held)
        try:
            damaged.rename(good)
            try: validate(folder, expected)
            except ValueError: passed('damaged_backup_hash_rejected')
            else: raise AssertionError('Damaged backup accepted')
        finally:
            good.unlink(missing_ok=True)
            held.rename(good)
        sentinel = temp / 'sentinel'; sentinel.write_text('preserve')
        original = folder / 'source.bundle'
        original.rename(folder / 'source.bundle.held')
        try:
            try: validate(folder, expected)
            except (ValueError, OSError): passed('missing_artifact_rejected')
            else: raise AssertionError('missing artifact accepted')
        finally: (folder / 'source.bundle.held').rename(original)
        passed('failure_checks_preserve_valid_data', sentinel.read_text() == 'preserve' and not Path('/etc/nwo-noc').exists())
        archive = temp / 'restore.tar'
        with archive.open('xb') as output:
            archive.chmod(0o600)
            run(['age', '-d', '-i', folder / 'backup.key', good], output=output)
        extracted = temp / 'extracted'; extracted.mkdir(mode=0o700)
        with tarfile.open(archive) as tar:
            members = safe_members(tar)
            names = {m.name for m in members}
            passed('complete_database_configuration_keys_documents_release', {'database.dump','redis.tar','installation.json','configuration/runtime.env','configuration/keys/signup','release/release.json','data/documents/synthetic-preservation.txt'} <= names)
            tar.extractall(extracted, members=members, filter='data')
        import re
        import policy
        approved=policy.approval(folder/'approval.json',controlled=True)
        state=json.loads((extracted/'installation.json').read_text())
        metadata=json.loads((extracted/'release/release.json').read_text())
        if state.get('purpose')!='controlled-test' or state.get('commit')!=approved['commit'] or state['commit']!=manifest['release_commit'] or not re.fullmatch(r'noc113-[a-f0-9]{12}',state.get('project','')) or metadata['approval']['images']!=manifest['images'] or any(manifest['images'].get(k)!=v for k,v in approved['images'].items()):
            raise ValueError('Recovered controlled-test source or image relationships invalid')
        import manager
        args = manager.parser().parse_args(['verify', '--controlled-test'])
        h = manager.Host(args)
        h.environment(); h.dependencies(); h.account(); h.directories()
        with restoration_guard(h):
            shutil.copytree(extracted / 'configuration', h.etc, dirs_exist_ok=True)
            state = json.loads((extracted / 'installation.json').read_text())
            release = h.opt / 'releases' / state['commit']
            shutil.copytree(extracted / 'release', release)
            restore_release_modes(members, release)
            for name in manager.DATA_DIRS:
                shutil.copytree(extracted / 'data' / name, h.lib / name, dirs_exist_ok=True)
            # Restore only reviewed identities, never arbitrary archive owners or setuid modes.
            restore_state_metadata(members,h.etc,h.lib)
            manager.write_json(h.state_path, state)
            h.prepare_ingress()
            h.compose(release, state, 'up', '-d', '--wait', 'db', 'redis')
            h.initialize_database(release, state)
            with (extracted / 'database.dump').open('rb') as dump:
                h.compose(release, state, 'exec', '-T', 'db', 'pg_restore', '-U', 'postgres', '-d', 'nwo_noc', '--role=noc_owner', '--no-owner', '--no-privileges', '--exit-on-error', input_file=dump)
            h.psql(release, state, h.role_sql(release))
            h.compose(release, state, 'run', '--rm', '--no-deps', 'migrate')
            passed('restored_migrations_compatible')
            with tarfile.open(extracted / 'redis.tar') as redis:
                passed('redis_archive_safe', bool(redis_restore_members(redis)))
            h.compose(release, state, 'stop', 'redis')
            redis_script = """
    import tarfile,shutil,os
    from pathlib import Path
    with tarfile.open('/backup.tar') as t:
     for m in t.getmembers():
      p=Path(m.name)
      if p.is_absolute() or '..' in p.parts or not(m.isfile() or m.isdir()) or not(m.name=='redis' or m.name.startswith('redis/')) or m.uid not in(0,REDIS_UID) or m.gid not in(0,REDIS_GID): raise ValueError('Unsafe Redis archive')
      dest=Path('/volume')/('/'.join(p.parts[1:]))
      if m.isdir(): dest.mkdir(parents=True,exist_ok=True)
      else:
       dest.parent.mkdir(parents=True,exist_ok=True)
       with t.extractfile(m) as src,dest.open('wb') as out: shutil.copyfileobj(src,out)
      os.chown(dest,0,0);dest.chmod(m.mode&0o777);os.chown(dest,m.uid,m.gid)
    """
            identity=run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',
                          '--entrypoint','sh',manifest['images']['redis'],'-ec','id -u redis; id -g redis'],operation_label='redis_runtime_identity').stdout.decode().split()
            if identity != [str(REDIS_UID),str(REDIS_GID)]:
                raise ValueError('Pinned Redis runtime identity changed; review restore compatibility')
            redis_script=chr(10).join((f'REDIS_UID={REDIS_UID}',f'REDIS_GID={REDIS_GID}',textwrap.dedent(redis_script)))
            probes=redis_restore_probe_programs(redis_script)
            for kind,field in [('baseline','permission_denial_reproduced'),('corrected','restricted_restore_verified')]:
                probe=run(['docker','run','--rm','--network','none','--read-only','--user','0:0','--cap-drop','ALL',
                           '--cap-add','CHOWN','--cap-add','DAC_OVERRIDE','--memory','128m','--pids-limit','128',
                           '--tmpfs','/volume:rw,noexec,nosuid,nodev,size=16m','-v',f'{extracted}/redis.tar:/backup.tar:ro',
                           '--entrypoint','python',manifest['images']['backend'],'-c',probes[kind]],operation_label='redis_'+kind+'_probe')
                proof=json.loads(probe.stdout)
                passed('redis_restricted_metadata_'+kind+'_probe',proof.get(field) is True and proof.get('effective_capabilities')==3)

            run(['docker','run','--rm','--network','none','--read-only','--user','0:0','--cap-drop','ALL','--cap-add','CHOWN','--cap-add','DAC_OVERRIDE',
                 '--mount',f"type=volume,src={state['project']}-redis,dst=/volume",'-v',f'{extracted}/redis.tar:/backup.tar:ro','--entrypoint','python',manifest['images']['backend'],'-c',redis_script],operation_label='redis_volume_restore')
            h.switch(release); h.register(release)
            h.guard.unlink()  # All signed data, keys and migrations restored before managed startup.
            run(['systemctl', 'start', 'nwo-noc.service'])
            h.start_ingress(release, state)
            result = run([release / 'verify.sh', '--controlled-test'])
            verification = json.loads(result.stdout)
            passed('restored_application_verification', all(c['status'] != 'FAILED' for c in verification['checks']))
            from urllib.request import build_opener, ProxyHandler, HTTPSHandler, Request
            import ssl
            auth = json.loads((folder / 'synthetic-auth.json').read_text())
            browser = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context(cafile=str(h.etc / 'tls-cert.pem'))))
            with browser.open(authentication_request(auth), timeout=15) as response:
                passed('restored_original_user_authentication', bool(json.load(response)['access_token']))
            history = h.compose(release,state,'exec','-T','db','psql','-U','postgres','-d','nwo_noc','-t','-A','-c',"SELECT count(*) FROM audit_logs WHERE action='installer.synthetic_sentinel';").stdout.strip()
            passed('preserved_monitoring_and_audit_history', history == b'1')
            sample = h.compose(release,state,'exec','-T','db','psql','-U','postgres','-d','nwo_noc','-t','-A','-c',"SELECT count(*) FROM telemetry_samples t JOIN devices d ON d.id=t.device_id WHERE d.external_id='noc119-recovery';").stdout.strip()
            passed('preserved_actual_telemetry_sample', sample == b'1')
            passed('preserved_redis_queue_state', h.compose(release,state,'exec','-T','redis','redis-cli','GET','noc119:preservation').stdout.strip()==b'synthetic')
            from retention_preservation import PROBE
            preservation=h.compose(release,state,'exec','-T','backend','python','-c',PROBE)
            passed('preserved_encrypted_cancellation_and_key',b'Encrypted cancellation record and restored key verified' in preservation.stdout)
            from bdc_preservation import PROBE as BDC_PROBE
            from cellular_preservation import PROBE as CELLULAR_PROBE
            from email_preservation import PROBE as EMAIL_PROBE
            from support_preservation import PROBE as SUPPORT_PROBE
            email_preservation=h.compose(release,state,'exec','-T','backend','python','-c',EMAIL_PROBE+'\n'+CELLULAR_PROBE+'\n'+BDC_PROBE+'\n'+SUPPORT_PROBE)
            passed('preserved_encrypted_support_and_canonical_links',b'Encrypted support conversation, ticket, verification and canonical links preserved' in email_preservation.stdout)
            passed('preserved_fcc_snapshot_and_digest',b'Encrypted FCC snapshot, license metadata and immutable digest preserved' in email_preservation.stdout)
            passed('preserved_cellular_dataset_and_history',b'Cellular dataset attribution and recorded history preserved' in email_preservation.stdout)
            passed('preserved_encrypted_email_and_suppression',b'Encrypted email evidence and shared suppression preserved' in email_preservation.stdout)
            if 'configuration/core-readonly/runtime/credentials.enc' in names:
                core_input = h.etc / 'core-readonly/runtime/credentials.enc'
                passed('preserved_encrypted_core_credentials', core_input.is_file())
                passed('restored_core_scope_does_not_auto_activate_on_other_host', not (h.lib / 'core-readonly.active').exists())
                core_probe = "from cryptography.fernet import Fernet;from pathlib import Path;import json;v=json.loads(Fernet(Path('/key').read_bytes()).decrypt(Path('/input').read_bytes()));assert len(v['mikrotik'])==2 and v['uisp_token'];print('restored core vault verified')"
                verified_core = run(['docker','run','--rm','--network=none','--read-only','--cap-drop=ALL','--user=10001:10001',
                                     '--mount',f'type=bind,src={h.etc / "keys/notifications"},dst=/key,readonly',
                                     '--mount',f'type=bind,src={core_input},dst=/input,readonly',
                                     '--entrypoint','python',manifest['images']['backend'],'-c',core_probe])
                passed('restored_core_credentials_decrypt_with_preserved_vault_key', verified_core.stdout.strip()==b'restored core vault verified')
            passed('preserved_document_bytes', (h.lib / 'documents/synthetic-preservation.txt').read_text() == 'synthetic document preservation')
            try: restore(folder, expected)
            except RuntimeError: passed('existing_restored_installation_cannot_be_overwritten')
            else: raise AssertionError('Existing restore accepted')
    print(json.dumps({'checks_passed':len(tests),'checks':tests,'independent_vm':True,'same_hypervisor_failure_domain':True,'real_vpn_mfa':False,'production_release_authorized':False}), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--folder', type=Path, required=True)
    p.add_argument('--expected-fingerprint')
    p.add_argument('--unpack',type=Path)
    a = p.parse_args()
    if a.unpack:unpack_transport(a.unpack,a.folder)
    elif a.expected_fingerprint:restore(a.folder,a.expected_fingerprint)
    else:p.error('Independent expected fingerprint required for restore')
