"""Real shell transport preparation with isolated package-command fixtures."""
import hashlib
import os
from pathlib import Path
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[2]
HELPER=ROOT/'backend/ubuntu-apt.sh'


def test_official_transport_rewrite_preserves_other_settings(tmp_path):
    original=tmp_path/'original.sources';target=tmp_path/'transport.sources'
    original.write_text('Types: deb\nURIs: http://archive.ubuntu.com/ubuntu http://us.archive.ubuntu.com/ubuntu http://security.ubuntu.com/ubuntu\nSuites: noble noble-security\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n# http://custom.example.invalid/ubuntu remains operator-managed\n')
    before=original.read_bytes()
    subprocess.run(['bash','-c','source "$HELPER"; noc_https_sources "$INPUT" "$OUTPUT"'],
                   env=dict(os.environ,HELPER=str(HELPER),INPUT=str(original),OUTPUT=str(target)),check=True)
    assert original.read_bytes()==before
    text=target.read_text()
    for host in ['archive.ubuntu.com','us.archive.ubuntu.com','security.ubuntu.com']:
        assert 'https://'+host+'/ubuntu' in text
    assert 'http://custom.example.invalid/ubuntu' in text
    assert 'Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg' in text
    assert 'Suites: noble noble-security' in text


@pytest.mark.parametrize('failure',[False,True])
def test_apt_uses_verified_ephemeral_sources_and_fails_closed(tmp_path,failure):
    if not Path('/etc/ssl/certs/ca-certificates.crt').is_file():pytest.skip('Host CA fixture required')
    bin=tmp_path/'bin';bin.mkdir();log=tmp_path/'commands';envfile=tmp_path/'bashenv'
    envfile.write_text('source() { ID=ubuntu; VERSION_ID=24.04; }\n')
    (bin/'id').write_text('#!/bin/bash\necho 0\n');(bin/'id').chmod(0o700)
    (bin/'apt-get').write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "$TEST_LOG"\nif [[ $TEST_FAIL = yes && " $* " = *" install "* ]]; then echo "E: synthetic package transport failure" >&2; exit 100; fi\n')
    (bin/'apt-get').chmod(0o700)
    sources=[p for p in Path('/etc/apt').glob('sources.list*') if p.is_file()]+list(Path('/etc/apt/sources.list.d').glob('*.sources'))+list(Path('/etc/apt/sources.list.d').glob('*.list'))
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    result=subprocess.run(['bash',str(HELPER),'install','ca-certificates'],
        env=dict(os.environ,PATH=str(bin)+':/usr/bin:/bin',BASH_ENV=str(envfile),TEST_LOG=str(log),TEST_FAIL='yes' if failure else 'no'),capture_output=True,text=True)
    assert result.returncode==(100 if failure else 0)
    commands=log.read_text().splitlines();assert len(commands)==2
    assert all('Verify-Peer=true' in c and 'Verify-Host=true' in c and 'Error-Mode=any' in c for c in commands)
    assert all('Dir::Etc::sourceparts=/tmp/noc-apt.' in c for c in commands)
    assert not any('allow-unauthenticated' in c or 'Verify-Peer=false' in c or '--fix-missing' in c for c in commands)
    assert before=={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
