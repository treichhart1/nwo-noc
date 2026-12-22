"""Build an explicitly instrumented, pinned performance control, never a release."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile

BASELINE = '415125e94cba15d9d720229d99d4405f17f02c18'
SECURITY_INPUTS = ('Dockerfile', 'requirements.lock', 'ubuntu-apt.sh', '.dockerignore')
OVERLAY = ('app/monitoring_benchmark.py', 'app/services/monitoring_profile.py',
           'app/services/monitoring_diagnostics.py')
APPLICATION = ('app/services/monitoring_alerts.py', 'app/services/monitoring_scheduler.py',
               'app/services/radio_observation.py', 'app/services/microwave_model.py')


def application_hashes(image):
    code = "from pathlib import Path; import hashlib,json; names="+repr(APPLICATION+OVERLAY)+"; print(json.dumps({n:hashlib.sha256((Path('/app')/n).read_bytes()).hexdigest() for n in names}))"
    return json.loads(subprocess.check_output(['docker','run','--rm','--network','none','--read-only',
        '--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python',image,'-c',code],text=True))


def runtime_fingerprint(image):
    code="from pathlib import Path; import hashlib; p=[Path('/var/lib/dpkg/status'),Path('/app/requirements.lock'),*sorted(Path('/opt/venv/lib/python3.12/site-packages').glob('*.dist-info/METADATA'))]; h=hashlib.sha256(); [(h.update(str(f).encode()),h.update(f.read_bytes())) for f in p]; print(h.hexdigest())"
    return subprocess.check_output(['docker','run','--rm','--network','none','--read-only',
        '--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python',image,'-c',code],text=True).strip()


def build(output, *, tag='noc138a-monitoring-control', candidate=None):
    root = Path(__file__).resolve().parents[2]
    raw = subprocess.check_output(['git','archive',BASELINE,'backend'],cwd=root)
    if len(raw)>64*1024*1024:
        raise ValueError('Unexpected control source size')
    with tempfile.TemporaryDirectory(prefix='noc138a-control-') as folder:
        destination = Path(folder)
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            for member in archive.getmembers():
                name=PurePosixPath(member.name)
                if name.is_absolute() or '..' in name.parts or not (member.isfile() or member.isdir()):
                    raise ValueError('Control archive must contain ordinary relative source files')
            archive.extractall(destination,filter='data')
        backend=destination/'backend'
        for name in OVERLAY:
            shutil.copyfile(root/'backend'/name,backend/name)
        # Keep current security floors/locks. No old package/runtime is restored
        # to improve a performance comparison. Only application code is old.
        for name in SECURITY_INPUTS:
            shutil.copyfile(root/'backend'/name,backend/name)
        result={'baseline_commit':BASELINE,'purpose':'synthetic performance control; never installer/release approval',
            'overlay_sha256':{name:hashlib.sha256((backend/name).read_bytes()).hexdigest() for name in OVERLAY},
            'security_inputs_sha256':{name:hashlib.sha256((backend/name).read_bytes()).hexdigest() for name in SECURITY_INPUTS},
            'baseline_application_sha256':{name:hashlib.sha256((backend/name).read_bytes()).hexdigest()
                for name in APPLICATION}}
        subprocess.run(['docker','build','-t',tag,str(backend)],check=True,cwd=root)
        result['image_id']=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag],text=True).strip()
        result['runtime_fingerprint']=runtime_fingerprint(result['image_id'])
        result['control_application_sha256']=application_hashes(result['image_id'])
        result['control_source_matches']=result['control_application_sha256']=={
            name:hashlib.sha256((backend/name).read_bytes()).hexdigest() for name in APPLICATION+OVERLAY}
        if candidate:
            result['candidate_id']=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',candidate],text=True).strip()
            result['candidate_runtime_fingerprint']=runtime_fingerprint(result['candidate_id'])
            result['packages_match']=result['runtime_fingerprint']==result['candidate_runtime_fingerprint']
            result['candidate_application_sha256']=application_hashes(result['candidate_id'])
            result['candidate_source_matches']=result['candidate_application_sha256']=={
                name:hashlib.sha256((root/'backend'/name).read_bytes()).hexdigest() for name in APPLICATION+OVERLAY}
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps(result,indent=2)+'\n')
        if candidate and not result['packages_match']:
            raise ValueError('Control/candidate package manifests differ; comparison is not controlled')
        if not result['control_source_matches'] or candidate and not result['candidate_source_matches']:
            raise ValueError('Built image monitoring modules do not match the recorded source')
        return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--candidate-image')
    args=parser.parse_args()
    print(json.dumps(build(args.output,candidate=args.candidate_image)))
