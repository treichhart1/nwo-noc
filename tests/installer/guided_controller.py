"""Build/audit lab bundle on the disposable CI controller; no real server target."""
import json
import os
from pathlib import Path
import subprocess
import sys
import hashlib
import tarfile
from terminal_driver import interact, authorization_answers

ROOT=Path(__file__).resolve().parents[2]


def run(argv, **kw):
    return subprocess.run([str(v) for v in argv], check=True, capture_output=True, timeout=2400, **kw)


def failure_flags(text):
    """Fixed classifications only; never copy raw build logs or credential URLs."""
    lower=text.lower()
    patterns={
        'read_only':('read-only file system',), 'permission_denied':('permission denied',),
        'noexec':('not executable',), 'invalid_argument':('unrecognized arguments',),
        'missing_file':('no such file or directory',), 'network':('connectionerror','network is unreachable'),
        'tls':('certificate_verify_failed','certificate verify failed'), 'docker_build':('failed to solve',),
        'dependency_vulnerability':('found ',), 'registry_auth':('unauthorized','incorrect username or password','401 unauthorized'),
        'registry_rate_limit':('toomanyrequests','429 too many','too many failed login attempts'),
        'dns':('temporary failure resolving','name or service not known'),
        'disk_full':('no space left on device',), 'package_hash':('hash mismatch','hashes do not match'),
        'package_missing':('no matching distribution found','unable to locate package'),
        'apt_signature':('no_pubkey','repository is not signed'),
    }
    return {key:any(phrase in lower for phrase in phrases) for key,phrases in patterns.items()}


def retain_private_build_diagnostics(prepared,target,retained,recipient=None):
    """AEAD-encrypted build logs only; decryption key never exists on the runner."""
    recipient=recipient or ROOT/'docs/release/NOC-140F/DIAGNOSTIC-RECIPIENT.pem'
    files=sorted(set(prepared.glob('build-*.log'))|set(prepared.glob('*.status.json')))
    if not files:return None
    if len(files)>64 or any(p.is_symlink() or not p.is_file() or p.stat().st_size>64*1024**2 for p in files):
        raise ValueError('Private build diagnostics exceed the bounded regular-file policy')
    archive=target/'private-build-diagnostics.tar'
    with tarfile.open(archive,'x') as bundle:
        for path in files:bundle.add(path,arcname=path.name,recursive=False)
    archive.chmod(0o600)
    encrypted=retained/'private-build-diagnostics.cms'
    if encrypted.exists():raise ValueError('Preserve existing encrypted diagnostics')
    run(['openssl','cms','-encrypt','-binary','-aes-256-gcm','-outform','DER',
         '-in',archive,'-out',encrypted,recipient])
    archive.unlink()  # Only the newly created transport copy; original logs retained.
    metadata={'format':1,'encryption':'CMS AES-256-GCM','files':len(files),
              'ciphertext_sha256':hashlib.sha256(encrypted.read_bytes()).hexdigest(),
              'recipient_sha256':hashlib.sha256(recipient.read_bytes()).hexdigest(),
              'private_key_on_runner':False,'purpose':'isolated installation build review only'}
    (retained/'private-build-diagnostics.json').write_text(json.dumps(metadata,indent=2)+'\n')
    return metadata


def main():
    if os.geteuid()!=0 or os.environ.get('GITHUB_ACTIONS')!='true' or not os.environ.get('GITHUB_RUN_ID','').isdigit():
        raise RuntimeError('Explicit disposable GitHub controller only')
    target=Path('/var/lib')/('noc123-guided-'+os.environ['GITHUB_RUN_ID'])
    target.mkdir(mode=0o700,exist_ok=False)
    source=target/'source'
    run(['git','-c',f'safe.directory={ROOT}','clone','--shared','--quiet',ROOT,source])
    run(['git','-C',source,'remote','set-url','origin','https://github.com/treichhart1/nwo-noc.git'])
    commit=run(['git','-C',source,'rev-parse','HEAD']).stdout.decode().strip()
    tree=run(['git','-C',source,'rev-parse','HEAD^{tree}']).stdout.decode().strip()
    key=target/'test-backup.key';run(['age-keygen','-o',key]);key.chmod(0o600)
    a={'purpose':'controlled-test','commit':commit,'tree':tree,'reference':'NOC123 disposable CI lab only','confirmation':'PREPARE ISOLATED LAB','ssh_host':'localhost','backup_recipient':run(['age-keygen','-y',key]).stdout.decode().strip(),'backup_destination':'synthetic independent recovery fixture',**{k:True for k in ('isolated_lab_authorized','private_management_reviewed','native_risks_reviewed','backup_custody_reviewed')}}
    auth=target/'authorize.json';auth.write_text(json.dumps(a));auth.chmod(0o600)
    prepared=target/'prepared'
    result=interact(['python3',str(source/'scripts/host/lab.py'),'prepare','--execute','--commit',commit,'--tree',tree,'--work',str(prepared)],
                    authorization_answers(a['reference'],a['backup_recipient'],'PREPARE ISOLATED LAB'),timeout=2400,
                    evidence=target/'preparation-terminal')
    retained=ROOT/'pilot-guided-evidence';retained.mkdir(mode=0o755,exist_ok=False)
    import shutil
    for record in prepared.rglob('*.json'):
        if record.name=='authorization.json':continue
        dest=retained/record.relative_to(prepared);dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(record,dest);dest.chmod(0o644)
    if result.returncode:
        try:retain_private_build_diagnostics(prepared,target,retained)
        except Exception as error:
            (retained/'private-diagnostics-unavailable.json').write_text(json.dumps({'error_type':type(error).__name__,'raw_logs_uploaded':False})+'\n')
        safe=[line for line in (result.stdout+result.stderr).decode(errors='replace').splitlines() if line.startswith(('Guided lab rejected:','Guided lab operation rejected/failed.'))]
        labels={}
        for log in prepared.glob('*.log'):
            text=log.read_text(errors='replace')
            labels[log.name]=failure_flags(text)
        progress=target/'preparation-terminal.json'
        if progress.exists():
            shutil.copyfile(progress,retained/'terminal-progress.json')
        # These two fixture containers receive only public lockfiles/cache paths,
        # never broker secrets, host credentials, customer data or private keys.
        # Keep their exact package-audit stderr for evidence; never build/TLS logs.
        import re
        for name in ('pip-audit.log','npm-audit.log'):
            log=prepared/name
            if log.exists():
                text=log.read_text(errors='replace')[-8000:]
                text=re.sub(r'https?://[^\s]+','<public-registry-url>',text)
                (retained/name).write_text(text)
                print(json.dumps({'public_lock_audit':name,'diagnostic':text}),file=sys.stderr,flush=True)
        failed={'source':commit,'purpose':'controlled-test','status':'FAIL','safe_error':safe[:1],'step_error_flags':labels}
        (retained/'failure-summary.json').write_text(json.dumps(failed,indent=2)+'\n')
        print(json.dumps(failed),file=sys.stderr,flush=True)
        raise RuntimeError('Guided preparation failed; sanitized partial evidence retained')
    # Assemble the real, checksum-bound source release artifact for the guest.
    # Its package entry and bare guided installer, not just explicit-manager flags,
    # must complete under a controlling terminal before any candidate is handed off.
    run(['python3',source/'scripts/release/build_provenance.py',prepared/'images'],cwd=source)
    sys.path.insert(0,str(source/'scripts/release'))
    from package_candidate import assemble
    package_dir=target/'installation-package'
    candidate=assemble(source,prepared,package_dir)
    package=package_dir/candidate['archive']
    package_sha=hashlib.sha256(package.read_bytes()).hexdigest()
    archive=target/'prepared.tar';run(['tar','-cf',archive,'-C',prepared,'.'])
    archive.chmod(0o600);os.chown(archive,int(os.environ['SUDO_UID']),int(os.environ['SUDO_GID']))
    package.chmod(0o600);os.chown(package,int(os.environ['SUDO_UID']),int(os.environ['SUDO_GID']))
    package_dir.chmod(0o711)
    target.chmod(0o711)
    print(json.dumps({'archive':str(archive),'source':commit,'tree':tree,'purpose':'controlled-test','prepared':True,
                      'installation_package':str(package),'installation_package_sha256':package_sha,
                      'interactive_preparation':'PASS'}))


if __name__=='__main__':main()
