"""Execute the actual image floor commands against old/fixed package fixtures."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('package,bad_version',[
 ('login','1:4.13+dfsg1-4ubuntu3.2'),('passwd','1:4.13+dfsg1-4ubuntu3.2'),
 ('login','0:4.13+dfsg1-4ubuntu3.4'),('passwd','0:4.13+dfsg1-4ubuntu3.4'),
 (None,None),
])
def test_actual_builder_and_runtime_reject_stale_shadow(tmp_path,package,bad_version):
    if not shutil.which('dpkg'):pytest.skip('Debian version-comparison executable required')
    helper=tmp_path/'dpkg-query'
    helper.write_text('''#!/bin/sh
if [ "$3" = "$BAD_PACKAGE" ]; then printf '%s' "$BAD_VERSION"; else printf '%s' '1:4.13+dfsg1-4ubuntu3.4'; fi
''');helper.chmod(0o700)
    commands=[line[4:] for line in (ROOT/'backend/Dockerfile').read_text().splitlines() if line.startswith('RUN dpkg --compare-versions') and ' login)' in line]
    assert len(commands)==2,'Both dependency builder and deployed runtime must enforce the floor'
    for command in commands:
        result=subprocess.run(['sh','-ec',command],env=dict(os.environ,PATH=str(tmp_path)+':'+os.environ['PATH'],BAD_PACKAGE=package or '',BAD_VERSION=bad_version or ''),capture_output=True,text=True)
        assert result.returncode==(1 if package else 0)


def test_vendor_snapshot_documents_fixed_noble_version():
    d=json.loads((ROOT/'docs/release/NOC-141A/UBUNTU-CVE-2026-150246.json').read_text())
    assert d['id']=='UBUNTU-CVE-2026-150246'
    noble=next(a for a in d['affected'] if a['package']['ecosystem']=='Ubuntu:24.04:LTS')
    assert {'fixed':'1:4.13+dfsg1-4ubuntu3.4'} in noble['ranges'][0]['events']


@pytest.mark.parametrize('rows',[
 [],[{'Class':'os-pkgs','Type':'ubuntu','Packages':[]}],
 [{'Class':'lang-pkgs','Type':'python-pkg','Packages':[{'Name':'synthetic','Version':'1'}]}],
 [{'Class':'os-pkgs','Type':'ubuntu','Packages':[{'Name':'synthetic'}]}],
])
def test_unidentified_or_empty_native_scan_is_not_clean(rows):
    import sys
    sys.path.insert(0,str(ROOT/'scripts/release'))
    from image_security import native_inventory_present
    assert not native_inventory_present(rows)


def test_complete_native_inventory_can_proceed_to_unsuppressed_findings_gate():
    import sys
    sys.path.insert(0,str(ROOT/'scripts/release'))
    from image_security import native_inventory_present
    assert native_inventory_present([{'Class':'os-pkgs','Type':'ubuntu','Packages':[{'Name':'login','Version':'1:4.13+dfsg1-4ubuntu3.4'}]}])


def test_actual_docker_compile_flags_replace_valid_timestamp_cache(tmp_path):
    import importlib.util
    import py_compile
    import shlex
    import sys
    source=tmp_path/'module.py';source.write_text('answer = 42\n')
    cache=Path(importlib.util.cache_from_source(str(source)))
    py_compile.compile(str(source),doraise=True,invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    assert int.from_bytes(cache.read_bytes()[4:8],'little')==0
    line=next(l for l in (ROOT/'backend/Dockerfile').read_text().splitlines() if l.startswith('RUN python -m compileall'))
    args=shlex.split(line[4:].split(' /opt/venv/',1)[0])
    subprocess.run([sys.executable,*args[1:],str(source)],check=True,capture_output=True)
    data=cache.read_bytes()
    assert int.from_bytes(data[4:8],'little')==3
    assert data[8:16]==importlib.util.source_hash(source.read_bytes())
