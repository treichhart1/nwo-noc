"""Actual offline guided installation in the independent disposable VM only."""
import json
from pathlib import Path
import shutil
import hashlib
import tarfile
import time
from terminal_driver import interact, authorization_answers


def install(source, evidence, work, recipient, secret, command, passed):
    prepared=Path(evidence)
    data=json.loads((prepared/'prepared.json').read_text())
    commit,tree=data['commit'],data['tree']
    a={'purpose':'controlled-test','commit':commit,'tree':tree,'reference':'NOC123 independent VM installation approval','confirmation':'INSTALL ISOLATED LAB','ssh_host':'localhost','backup_recipient':recipient,'backup_destination':'synthetic second-host encrypted recovery',**{k:True for k in ('isolated_lab_authorized','private_management_reviewed','native_risks_reviewed','backup_custody_reviewed')}}
    auth=work/'guided-authorization.json';auth.write_text(json.dumps(a));auth.chmod(0o600)
    argv=['python3',source/'scripts/host/lab.py','install','--execute','--commit',commit,'--tree',tree,'--work',prepared,'--authorization-file',auth,'--password-stdin']
    plan=command(['python3',source/'scripts/host/lab.py','plan','--commit',commit,'--tree',tree])
    report=json.loads(plan.stdout)
    passed('guided_plan_no_authorization_or_mutation',report['changes_authorized'] is False and not Path('/opt/nwo-noc').exists())
    # Preserve complete corrupted copies; never overwrite or clean the valid evidence.
    for name in ('purpose','source','missing-image','altered-report'):
        bad=work/('guided-negative-'+name);shutil.copytree(prepared,bad)
        if name=='altered-report':(bad/'npm-audit.json').write_text('{}')
        else:
            item=json.loads((bad/'prepared.json').read_text())
            if name=='purpose':item['purpose']='release'
            if name=='source':item['commit']='f'*40
            if name=='missing-image':del item['images']['backend']
            (bad/'prepared.json').write_text(json.dumps(item))
        attempt=list(argv);attempt[attempt.index('--work')+1]=bad
        result=command(attempt,data=(secret+'\n').encode(),success=False)
        passed('guided_reject_'+name,result.returncode!=0 and not Path('/opt/nwo-noc').exists())
    archive=Path('/home/nocpilot/installation-package.tar.gz')
    extracted=work/'actual-release-package';extracted.mkdir(mode=0o700)
    with tarfile.open(archive) as package:
        if any(not m.isfile() or Path(m.name).is_absolute() or '..' in Path(m.name).parts for m in package.getmembers()):
            raise RuntimeError('Unsafe release artifact member')
        package.extractall(extracted,filter='data')
    roots=list(extracted.iterdir())
    if len(roots)!=1:raise RuntimeError('One release artifact root required')
    entry=roots[0]
    command(['sha256sum','-c','CONTENTS.sha256'],cwd=entry)
    # Reuse the exact scanned preparation via the real documented guided path.
    # No monkeypatching, password-stdin or authorization files on successful entry.
    interactive_prepared=Path('/root')/('nwo-noc-lab-'+commit[:12])
    shutil.copytree(prepared,interactive_prepared)
    interactive_prepared.chmod(0o700)
    answers=[('Type ISOLATED LAB to select controlled-test installation', 'ISOLATED LAB')]
    answers+=authorization_answers(a['reference'],recipient,'INSTALL ISOLATED LAB')
    answers += [('New administrator password (never logged): ',secret),('Confirm administrator password: ',secret)]
    started=time.monotonic()
    result=interact(['bash',entry/'install.sh'],answers,cwd=entry,secrets=(secret,),timeout=2400,
                    evidence=work/'interactive-terminal')
    report={'actual_package_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
            'controlling_terminal':True,'entry':'bash install.sh (no arguments)',
            'authorization_file_used':False,'password_stdin_used':False,
            'password_not_in_terminal_output':secret.encode() not in result.stdout,
            'elapsed_seconds':round(time.monotonic()-started,3),'exit_code':result.returncode}
    (work/'interactive-installation.json').write_text(json.dumps(report,indent=2)+'\n')
    (work/'interactive-installation.log').write_bytes(result.stdout)
    (work/'interactive-installation.log').chmod(0o600)
    print(json.dumps({'interactive_installation':report}),flush=True)
    passed('guided_actual_package_interactive_install_and_verify',result.returncode==0)
    duplicate=command(argv,data=(secret+'\n').encode(),success=False)
    passed('guided_existing_install_rejected',duplicate.returncode!=0)
    return result,interactive_prepared/'approval.json',interactive_prepared/'lab.crt',interactive_prepared/'lab.key'
