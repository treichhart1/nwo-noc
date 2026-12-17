"""Real shell transport preparation with isolated package-command fixtures."""
import hashlib
import os
from pathlib import Path
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[2]
HELPER=ROOT/'backend/ubuntu-apt.sh'


def sandbox_install(bin):
    # Unit fixtures are not root and may not chown. Assert the exact requested
    # sandbox identity, then model only directory creation; real Ubuntu execution
    # covers actual _apt ownership and mirror-method operation.
    f=bin/'install'
    f.write_text('#!/bin/bash\n[[ $* = "-d -o _apt -g root -m 700 "* ]] || exit 98\nshift 7\nexec /usr/bin/install -d -m 700 "$@"\n')
    f.chmod(0o700)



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
    bin=tmp_path/'bin';bin.mkdir();sandbox_install(bin);log=tmp_path/'commands';envfile=tmp_path/'bashenv'
    envfile.write_text('source() { ID=ubuntu; VERSION_ID=24.04; }\n')
    (bin/'id').write_text('#!/bin/bash\necho 0\n');(bin/'id').chmod(0o700)
    (bin/'apt-get').write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "$TEST_LOG"\nif [[ $TEST_FAIL = yes && " $* " = *" install "* ]]; then echo "E: synthetic package transport failure" >&2; exit 100; fi\n')
    (bin/'apt-get').chmod(0o700)
    sources=[p for p in Path('/etc/apt').glob('sources.list*') if p.is_file()]+list(Path('/etc/apt/sources.list.d').glob('*.sources'))+list(Path('/etc/apt/sources.list.d').glob('*.list'))
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    result=subprocess.run(['bash',str(HELPER),'install','ca-certificates'],
        env=dict(os.environ,PATH=str(bin)+':/usr/bin:/bin',BASH_ENV=str(envfile),TEST_LOG=str(log),TEST_FAIL='yes' if failure else 'no'),capture_output=True,text=True)
    assert result.returncode==(100 if failure else 0)
    commands=log.read_text().splitlines();assert len(commands)==(2 if failure else 3)
    assert all('Verify-Peer=true' in c and 'Verify-Host=true' in c and 'Error-Mode=any' in c for c in commands)
    assert all('Dir::Etc::sourceparts=/tmp/noc-apt.' in c for c in commands)
    assert not any('allow-unauthenticated' in c or 'Verify-Peer=false' in c or '--fix-missing' in c for c in commands)
    assert before=={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}


@pytest.mark.parametrize('mode,expected_calls,expected_result',[('transient',5,0),('persistent',6,100),('signature',2,100),('hash',2,100)])
def test_bounded_verified_download_before_dpkg(tmp_path,mode,expected_calls,expected_result):
    bin=tmp_path/'bin';bin.mkdir();sandbox_install(bin);log=tmp_path/'commands';envfile=tmp_path/'bashenv'
    envfile.write_text('source() { ID=ubuntu; VERSION_ID=24.04; }\n')
    for name,script in {'id':'echo 0','sleep':':','apt-get':'''printf '%s\\n' "$*" >> "$TEST_LOG"
if [[ " $* " = *' --download-only '* ]]; then
  if [[ $TEST_MODE = signature ]]; then echo 'E: repository is not signed'; exit 100; fi
  if [[ $TEST_MODE = hash ]]; then echo 'E: Hash Sum mismatch'; exit 100; fi
  if [[ $TEST_MODE = persistent || ! -f $TEST_MARK ]]; then touch "$TEST_MARK"; echo 'E: Failed to fetch https://archive.ubuntu.com/ubuntu/synthetic.deb 404 Not Found'; exit 100; fi
fi
'''} .items():
        f=bin/name;f.write_text('#!/bin/bash\n'+script+'\n');f.chmod(0o700)
    result=subprocess.run(['bash',str(HELPER),'install','ca-certificates'],env=dict(os.environ,PATH=str(bin)+':/usr/bin:/bin',BASH_ENV=str(envfile),TEST_LOG=str(log),TEST_MODE=mode,TEST_MARK=str(tmp_path/'mark')),capture_output=True,text=True)
    assert result.returncode==expected_result
    commands=log.read_text().splitlines();assert len(commands)==expected_calls
    installs=[c for c in commands if '--no-download install' in c]
    assert len(installs)==(1 if expected_result==0 else 0)
    assert all('Verify-Peer=true' in c and 'Verify-Host=true' in c and 'Error-Mode=any' in c for c in commands)


def test_mirror_method_has_sandbox_owned_auxiliary_cache(tmp_path):
    # Regress the real hosted Ubuntu mirror+file method failure: its auxiliary
    # mirror cache must exist and be accessible to the unprivileged APT user.
    bin=tmp_path/'bin';bin.mkdir();sandbox_install(bin);envfile=tmp_path/'bashenv'
    envfile.write_text('source() { ID=ubuntu; VERSION_ID=24.04; }\n')
    (bin/'id').write_text('#!/bin/bash\necho 0\n');(bin/'id').chmod(0o700)
    (bin/'apt-get').write_text('''#!/bin/bash
for arg in "$@"; do
 if [[ $arg = Dir::State::lists=* ]]; then
  cache=${arg#*=}
  [[ $(stat -c %a "${cache%/lists}") = 711 ]] || exit 81
  [[ $(stat -c %a "$cache/auxfiles") = 700 ]] || exit 83
 fi
done
''');(bin/'apt-get').chmod(0o700)
    result=subprocess.run(['bash',str(HELPER),'install','ca-certificates'],env=dict(os.environ,PATH=str(bin)+':/usr/bin:/bin',BASH_ENV=str(envfile)),capture_output=True,text=True)
    assert result.returncode==0,result.stderr
