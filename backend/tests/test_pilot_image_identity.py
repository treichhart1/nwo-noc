"""Canonical test image must never silently move with a mutable current URL."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests/installer'))
spec=importlib.util.spec_from_file_location('pilot_image_module',ROOT/'tests/installer/pilot_vms.py')
pilot=importlib.util.module_from_spec(spec);spec.loader.exec_module(pilot)


def test_dated_image_retains_reviewed_bytes_and_no_mutable_fallback():
    image=json.loads((ROOT/'deploy/pilot-vm-image.json').read_text())
    base='https://cloud-images.ubuntu.com/noble/20261017/'
    assert image['url']==base+'noble-server-cloudimg-amd64.img'
    assert image['source']==base+'SHA256SUMS'
    assert image['sha256']=='04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94'


def test_download_failure_records_actual_bytes_not_an_image_pass(tmp_path):
    image=json.loads((ROOT/'deploy/pilot-vm-image.json').read_text())
    path=tmp_path/'ubuntu.img';path.write_bytes(b'partial synthetic download')
    row=pilot.image_download_evidence(image,path,3.25)
    assert row['observed_sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
    assert row['observed_sha256']!=row['expected_sha256']
    assert row['bytes']==26 and row['elapsed_seconds']==3.25 and row['guest_started'] is False


def test_missing_image_records_unavailable_identity(tmp_path):
    image=json.loads((ROOT/'deploy/pilot-vm-image.json').read_text())
    row=pilot.image_download_evidence(image,tmp_path/'absent',1)
    assert row['observed_sha256'] is None and row['bytes']==0


def test_controller_failure_preserves_private_diagnostics_without_public_stderr(tmp_path,monkeypatch):
    from types import SimpleNamespace
    import private_diagnostics
    import pytest
    (tmp_path/'pilot-vm-evidence').mkdir()
    monkeypatch.setattr(pilot,'ROOT',tmp_path)
    monkeypatch.setattr(pilot.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=1,stdout=b'synthetic private stdout',stderr=b'synthetic private browser error'))
    retained=[]
    monkeypatch.setattr(private_diagnostics,'retain',lambda *args:retained.append(args))
    with pytest.raises(RuntimeError) as caught:
        pilot.run(['node','synthetic'])
    assert retained==[(tmp_path/'pilot-vm-evidence',tmp_path/'pilot-vm-evidence-private',b'synthetic private stdout',b'synthetic private browser error')]
    assert 'synthetic private' not in str(caught.value)


def test_installed_browser_api_trust_uses_exact_guest_certificate_without_bypass():
    source=(ROOT/'tests/installer/pilot_vms.py').read_text()
    assert "cert.write_bytes(sender.ssh('sudo cat /etc/nwo-noc/tls-cert.pem').stdout)" in source
    assert 'NODE_EXTRA_CA_CERTS=str(cert)' in source
    browser=(ROOT/'tests/installer/installed_gui.mjs').read_text()
    assert 'ignoreHTTPSErrors:false' in browser
    assert 'ignoreHTTPSErrors:true' not in browser
    assert 'NODE_TLS_REJECT_UNAUTHORIZED' not in source
