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
