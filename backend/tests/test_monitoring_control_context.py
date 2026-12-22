"""Historical controls retain current build security inputs and original app code."""
import hashlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/release'))
import monitoring_control


def test_actual_archived_control_keeps_current_inputs_and_old_application(tmp_path, monkeypatch):
    original_output = subprocess.check_output
    original_run = subprocess.run
    historical = {name: original_output(['git', 'show', f'{monitoring_control.BASELINE}:backend/{name}'], cwd=ROOT)
                  for name in monitoring_control.APPLICATION}
    built_hashes = {}

    def docker_build(argv, **kwargs):
        if argv[:2] != ['docker', 'build']:
            return original_run(argv, **kwargs)
        context = Path(argv[-1])
        for name in ('Dockerfile', 'requirements.lock', 'ubuntu-apt.sh', '.dockerignore'):
            assert (context / name).read_bytes() == (ROOT / 'backend' / name).read_bytes()
        assert b'COPY ubuntu-apt.sh ' in (context / 'Dockerfile').read_bytes()
        for name, raw in historical.items():
            assert (context / name).read_bytes() == raw
        for name in monitoring_control.OVERLAY:
            assert (context / name).read_bytes() == (ROOT / 'backend' / name).read_bytes()
        built_hashes.update({name: hashlib.sha256((context / name).read_bytes()).hexdigest()
                            for name in monitoring_control.APPLICATION + monitoring_control.OVERLAY})
        return subprocess.CompletedProcess(argv, 0)

    def output(argv, **kwargs):
        if argv[:2] == ['docker', 'image']:
            return 'sha256:' + 'a' * 64 + '\n'
        return original_output(argv, **kwargs)

    monkeypatch.setattr(monitoring_control.subprocess, 'run', docker_build)
    monkeypatch.setattr(monitoring_control.subprocess, 'check_output', output)
    monkeypatch.setattr(monitoring_control, 'runtime_fingerprint', lambda image: 'identical-current-packages')
    monkeypatch.setattr(monitoring_control, 'application_hashes', lambda image: built_hashes.copy())
    report = monitoring_control.build(tmp_path / 'control.json')
    assert report['control_source_matches'] is True
    assert set(report['security_inputs_sha256']) == {'Dockerfile', 'requirements.lock', 'ubuntu-apt.sh', '.dockerignore'}
    assert all(report['security_inputs_sha256'][name] == hashlib.sha256((ROOT / 'backend' / name).read_bytes()).hexdigest()
               for name in report['security_inputs_sha256'])
