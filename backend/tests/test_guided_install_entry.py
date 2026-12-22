"""Actual entry-point orchestration; no host packages or services changed."""
from pathlib import Path
import subprocess
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/host'))
import guided_install as guided
from policy import Reject


def sandbox_apt_install(bin):
    # Bootstrap fixtures run without root/chown privileges. Require the exact
    # _apt sandbox request; actual ownership is covered by Ubuntu mirror tests.
    path=bin/'install'
    path.write_text('#!/bin/bash\n[[ $* = "-d -o _apt -g root -m 700 "* ]] || exit 98\nshift 7\nexec /usr/bin/install -d -m 700 "$@"\n')
    path.chmod(0o700)


@pytest.fixture(autouse=True)
def restore_private_mask():
    old=guided.os.umask(0o077)
    try:yield
    finally:guided.os.umask(old)


def setup(monkeypatch,tmp_path):
    calls=[]
    monkeypatch.setattr(guided.os,'geteuid',lambda:0)
    monkeypatch.setattr(guided,'WORK_ROOT',tmp_path)
    monkeypatch.setattr(guided.lab,'existing_install',lambda:calls.append('existing'))
    monkeypatch.setattr(guided.lab,'git',lambda *a:'b'*40 if a[-1]=='HEAD^{tree}' else 'a'*40)
    monkeypatch.setattr(guided.lab,'source_check',lambda *a:calls.append('source'))
    monkeypatch.setattr(guided.subprocess,'run',lambda *a,**k:calls.append('bootstrap'))
    monkeypatch.setattr(guided.shutil,'which',lambda name:None)
    monkeypatch.setattr(guided.lab,'main',lambda argv:(calls.append(tuple(argv)) or 0))
    monkeypatch.setattr(guided.lab.preflight,'collect',lambda:{})
    monkeypatch.setattr(guided.lab,'require_install_preflight',lambda report:calls.append('preflight'))
    return calls


def test_bare_entry_never_selects_production_and_keeps_separate_approvals(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path)
    old=guided.os.umask(0o077)
    try:assert guided.main(prompt=lambda _: 'ISOLATED LAB')==0
    finally:guided.os.umask(old)
    assert calls[:3]==['existing','source','bootstrap']
    assert [c[0] for c in calls if isinstance(c,tuple)]==['plan','prepare','install']
    assert all('--execute' in c for c in calls if isinstance(c,tuple) and c[0]!='plan')


def test_failed_readiness_never_builds_images(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path)
    monkeypatch.setattr(guided.lab,'require_install_preflight',lambda _:(_ for _ in ()).throw(Reject('readiness')))
    with pytest.raises(Reject):guided.main(prompt=lambda _:'ISOLATED LAB')
    assert not any(isinstance(c,tuple) and c[0] in ('prepare','install') for c in calls)


def test_existing_install_rejected_before_bootstrap(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path)
    monkeypatch.setattr(guided.lab,'existing_install',lambda:(_ for _ in ()).throw(Reject('existing')))
    with pytest.raises(Reject):guided.main(prompt=lambda _: 'ISOLATED LAB')
    assert not calls


def test_declined_mode_performs_no_host_changes(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path)
    with pytest.raises(Reject):guided.main(prompt=lambda _:'PRODUCTION')
    assert calls==['existing','source']


def test_prebootstrap_flag_still_requires_dependency_validation(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path);monkeypatch.setenv('NOC_GUIDED_BOOTSTRAPPED','1')
    monkeypatch.setattr(guided.lab,'dependencies',lambda:(_ for _ in ()).throw(Reject('missing prerequisite')))
    with pytest.raises(Reject):guided.main(prompt=lambda _:'ISOLATED LAB')
    assert 'bootstrap' not in calls


def test_ready_vm_does_not_repeat_package_installation(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path)
    monkeypatch.setattr(guided.lab,'dependencies',lambda:None)
    monkeypatch.setattr(guided.shutil,'which',lambda name:'/usr/sbin/'+name)
    assert guided.main(prompt=lambda _:'ISOLATED LAB')==0
    assert 'bootstrap' not in calls


def test_failed_preparation_never_installs(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path)
    def phase(argv):calls.append(tuple(argv));return int(argv[0]=='prepare')
    monkeypatch.setattr(guided.lab,'main',phase)
    assert guided.main(prompt=lambda _:'ISOLATED LAB')==1
    assert not any(isinstance(c,tuple) and c[0]=='install' for c in calls)


def test_reviewed_existing_preparation_not_overwritten(monkeypatch,tmp_path):
    calls=setup(monkeypatch,tmp_path);work=tmp_path/('nwo-noc-lab-'+'a'*12);work.mkdir()
    monkeypatch.setattr(guided.lab,'protected_work',lambda p:calls.append('private'))
    monkeypatch.setattr(guided.lab,'validate_evidence',lambda *a:calls.append('verify'))
    assert guided.main(prompt=lambda _:'ISOLATED LAB')==0
    assert 'verify' in calls and not any(isinstance(c,tuple) and c[0]=='prepare' for c in calls)


def test_bootstrap_preserves_existing_docker_packages(tmp_path):
    root=Path(__file__).resolve().parents[2];bin=tmp_path/'bin';bin.mkdir();sandbox_apt_install(bin);log=tmp_path/'commands'
    envfile=tmp_path/'bashenv'
    envfile.write_text('source() { ID=ubuntu; VERSION_ID=24.04; }\n')
    for name in ('id','docker','apt-get','systemctl','python3','age','openssl'):
        script='#!/bin/bash\nprintf "%s\\n" "'+name+' $*" >> "$TEST_LOG"\n'
        if name=='id':script+='echo 0\n'
        (bin/name).write_text(script);(bin/name).chmod(0o700)
    import os
    env=dict(os.environ,PATH=str(bin)+':/usr/bin:/bin',BASH_ENV=str(envfile),TEST_LOG=str(log))
    subprocess.run(['bash',str(root/'scripts/release/bootstrap-ubuntu.sh')],env=env,check=True,capture_output=True)
    lines=log.read_text().splitlines();packages=next(l for l in lines if l.startswith('apt-get ') and ' install -y ' in l)
    assert 'docker.io' not in packages and 'docker-compose-v2' not in packages
    assert not any(l.startswith('systemctl') for l in lines)


@pytest.mark.parametrize('provider,plugin',[('docker-ce-cli','docker-buildx-plugin'),('docker.io','docker-buildx')])
def test_missing_buildx_installs_only_matching_plugin(tmp_path,provider,plugin):
    root=Path(__file__).resolve().parents[2];bin=tmp_path/'bin';bin.mkdir();sandbox_apt_install(bin);log=tmp_path/'commands'
    envfile=tmp_path/'bashenv';envfile.write_text('source() { ID=ubuntu; VERSION_ID=24.04; }\n')
    scripts={
        'id':'echo 0',
        'docker':'if [[ $1 = buildx && ! -f "$TEST_PLUGIN_READY" ]]; then exit 1; fi',
        'dpkg-query':'if [[ ${!#} = "$TEST_PROVIDER" ]]; then echo "install ok installed"; else exit 1; fi',
        'apt-get':'if [[ " $* " = *" install "* ]]; then touch "$TEST_PLUGIN_READY"; fi',
        'systemctl':':','python3':':','age':':','openssl':':',
    }
    for name,body in scripts.items():
        p=bin/name;p.write_text('#!/bin/bash\nprintf "%s\\n" "'+name+' $*" >> "$TEST_LOG"\n'+body+'\n');p.chmod(0o700)
    import os
    env=dict(os.environ,PATH=str(bin)+':/usr/bin:/bin',BASH_ENV=str(envfile),TEST_LOG=str(log),
             TEST_PLUGIN_READY=str(tmp_path/'ready'),TEST_PROVIDER=provider)
    subprocess.run(['bash',str(root/'scripts/release/bootstrap-ubuntu.sh')],env=env,check=True,capture_output=True)
    lines=log.read_text().splitlines();packages=next(l for l in lines if l.startswith('apt-get ') and ' install -y ' in l)
    assert plugin in packages
    assert ' docker.io' not in packages and ' docker-compose-v2' not in packages
    assert not any(l.startswith('systemctl') for l in lines)
