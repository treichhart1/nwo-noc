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
