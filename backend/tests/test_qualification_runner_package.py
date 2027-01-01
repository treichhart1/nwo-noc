"""Actual temporary git source identity and deterministic review-only packaging."""
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
import package_qualification_runner as package


def test_review_kit_is_deterministic_and_bound_to_clean_source(tmp_path,monkeypatch):
    root=tmp_path/'source';root.mkdir()
    for name in ['scripts/release/tool.py','deploy/qualification/example.yml','docs/release/NOC-140C/README.md']:
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('reviewed synthetic content\n')
    subprocess.run(['git','init',str(root)],check=True,capture_output=True)
    subprocess.run(['git','add','.'],cwd=root,check=True)
    subprocess.run(['git','-c','user.name=Offline Test','-c','user.email=fixture@example.invalid','commit','-m','Synthetic source'],cwd=root,check=True,capture_output=True)
    monkeypatch.setattr(package,'ROOT',root)
    a=package.build(tmp_path/'a');b=package.build(tmp_path/'b')
    assert a.read_bytes()==b.read_bytes()
    with tarfile.open(fileobj=io.BytesIO(a.read_bytes()),mode='r:gz') as t:
        source=json.load(t.extractfile('noc140c-qualification-runner/SOURCE.json'))
        assert source['production_authorized'] is False and source['requires_complete_reviewed_checkout']
        assert source['source_commit']==subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
        assert all(not p.name.startswith('/') and '..' not in p.name.split('/') for p in t.getmembers())
        checks=t.extractfile('noc140c-qualification-runner/SHA256SUMS').read().decode()
        for line in checks.splitlines():
            digest,name=line.split('  ');assert hashlib.sha256(t.extractfile('noc140c-qualification-runner/'+name).read()).hexdigest()==digest
    (root/'unreviewed').write_text('unfinished change')
    with pytest.raises(ValueError,match='Clean'):package.build(tmp_path/'unsafe')


SCANNED = ['image_security.py', 'image_sbom.py', 'build_provenance.py']


@pytest.mark.parametrize('blocked,mode,ran', [(False, [], [*SCANNED, 'prepare', 'qualification_preflight.py', 'plan']),
    (False, ['--execute'], [*SCANNED, 'prepare', 'qualification_preflight.py', 'execute']), (True, ['--execute'], [*SCANNED, 'prepare', 'qualification_preflight.py'])])
def test_phase_script_checks_the_host_first_and_runs_only_when_told(tmp_path, blocked, mode, ran):
    source = tmp_path/'source'; (source/'scripts/release').mkdir(parents=True); tools = tmp_path/'bin'; tools.mkdir()
    script = source/'scripts/release/qualify_phase.sh'; script.write_bytes((Path(__file__).resolve().parents[2]/'scripts/release/qualify_phase.sh').read_bytes())
    for name, body in {'git': 'exit 0', 'docker': 'echo sha256:' + 'a'*64, 'python3': 'echo "$@" >> "$CALLS"; case "$1" in *preflight*) exit $BLOCKED;; esac'}.items():
        (tools/name).write_text('#!/bin/sh\n' + body + '\n'); (tools/name).chmod(0o755)
    env = {'PATH': f'{tools}:/usr/bin:/bin', 'CALLS': str(tmp_path/'calls'), 'BLOCKED': '2' if blocked else '0', 'NOC_QUALIFICATION_ROOT': str(tmp_path/'q'),
           'AUTH_REFERENCE': 'TEST-1', 'LEASE_EXPIRES_AT': '2026-12-31T00:00:00Z'}
    result = subprocess.run(['bash', str(script), 'six-hour', *mode], env=env, capture_output=True, text=True)
    assert result.returncode == (2 if blocked else 0), result.stderr
    calls = [c for c in (tmp_path/'calls').read_text().splitlines()]
    assert ['execute' if '--execute' in c else 'plan' if ' run ' in c else 'prepare' if ' prepare ' in c else Path(c.split()[0]).name for c in calls] == ran
    lines = (tmp_path/'calls').read_text()
    assert '--customers 1000 --devices 1000 ' in lines
    subprocess.run(['bash', str(script), 'six-hour'], env=env | {'QUALIFICATION_DEVICES': '500', 'NOC_QUALIFICATION_ROOT': str(tmp_path/'q500')}, capture_output=True)
    assert '--customers 1000 --devices 500 ' in (tmp_path/'calls').read_text()
    assert subprocess.run(['bash', str(script), 'six-hour'], env=env | {'QUALIFICATION_DEVICES': '250'}, capture_output=True).returncode == 2
    assert subprocess.run(['bash', str(script), 'shorter'], env=env, capture_output=True).returncode == 2
