"""Single interactive lab entry point over existing approved preparation/install.

Explicit-argument production invocation remains in manager.py. This entry point
cannot select production mode or silently resume an incomplete installation.
"""
import os
import shutil
from pathlib import Path
import subprocess
import sys

import lab
import secure_terminal
from policy import Reject

WORK_ROOT=Path('/root')

def main(prompt=None):
    os.umask(0o077)
    if os.geteuid()!=0:
        raise Reject('Run sudo bash install.sh on the separately authorized isolated Ubuntu host')
    if prompt is None:
        if not sys.stdin.isatty():
            raise Reject('Interactive terminal required; explicit reviewed manifest arguments remain supported')
        secure_terminal.require_terminal()
        prompt=input
    # Read-only guards before packages, work directories, certificates or images.
    lab.existing_install()
    commit=lab.git('rev-parse','HEAD');tree=lab.git('rev-parse','HEAD^{tree}')
    lab.source_check(commit,tree)
    print('ISOLATED LAB ONLY. No production authorization. Source '+commit+' tree '+tree,flush=True)
    if prompt('Type ISOLATED LAB to select controlled-test installation: ').strip()!='ISOLATED LAB':
        raise Reject('No installation mode authorized; no host changes made')
    print('[1/4] Check existing dependencies; preserve existing Docker and Compose',flush=True)
    if os.environ.get('NOC_GUIDED_BOOTSTRAPPED')=='1':
        lab.dependencies()  # An environment flag never substitutes for checks.
    else:
        try:
            lab.dependencies()
            ready=bool(shutil.which('logrotate'))
        except Reject:ready=False
        if ready:print('Existing prerequisites verified; no package installation or service reconfiguration.',flush=True)
        else:subprocess.run(['/bin/bash',str(lab.SOURCE/'scripts/release/bootstrap-ubuntu.sh')],check=True,env=lab.environment())
    common=['--commit',commit,'--tree',tree]
    print('[2/4] Read-only installation plan and readiness checks',flush=True)
    if lab.main(['plan',*common]):return 1
    lab.require_install_preflight(lab.preflight.collect())
    work=WORK_ROOT/('nwo-noc-lab-'+commit[:12])
    if work.exists() or work.is_symlink():
        # Existing verified evidence may be reviewed, never overwritten/rebuilt.
        lab.protected_work(work)
        lab.validate_evidence(work,commit,tree)
        print('[3/4] Existing exact-source preparation verified; separate install approval still required',flush=True)
    else:
        print('[3/4] Separate preparation authorization, audits and image evidence',flush=True)
        if lab.main(['prepare',*common,'--work',str(work),'--execute']):return 1
    print('[4/4] Separate installation authorization and private administrator prompt',flush=True)
    result=lab.main(['install',*common,'--work',str(work),'--execute'])
    if result==0:print('Installation verified. Private GUI and first-run guide: https://localhost:18090/?workspace=settings (use the printed approved SSH tunnel).',flush=True)
    return result


if __name__=='__main__':
    try:raise SystemExit(main())
    except (EOFError,KeyboardInterrupt):
        print('Guided installation interrupted. Existing data and protected preparation evidence retained; no implicit approval or automatic retry.',file=sys.stderr)
        raise SystemExit(130)
    except (Reject,OSError,ValueError,subprocess.SubprocessError) as error:
        print('Guided installation stopped: '+(str(error) if isinstance(error,Reject) else type(error).__name__)+
              '. Existing data and preparation evidence retained; do not delete volumes to retry.',file=sys.stderr)
        raise SystemExit(1)
