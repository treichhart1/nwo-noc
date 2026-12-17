"""Credential isolation and bounded retry contracts, without provider credentials."""
import importlib.util
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ci_registry', ROOT/'tests/installer/ci_registry.py')
registry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(registry)


def setup_env(monkeypatch, tmp_path):
    original = tmp_path/'original';original.mkdir()
    data = {'auths':{'https://index.docker.io/v1/':{'auth':'synthetic-stale-credential'}},'proxies':{'default':{'httpsProxy':'http://synthetic-proxy.invalid'}}}
    (original/'config.json').write_text(json.dumps(data))
    temp = tmp_path/'runner';temp.mkdir()
    for key,value in {'GITHUB_ACTIONS':'true','GITHUB_RUN_ID':'123','RUNNER_TEMP':str(temp),'GITHUB_ENV':str(tmp_path/'env'),'GITHUB_PATH':str(tmp_path/'path'),'DOCKER_CONFIG':str(original),'NOC_DOCKERHUB_USER':'','NOC_DOCKERHUB_TOKEN':''}.items():monkeypatch.setenv(key,value)
    return original, temp, data


def test_ci_only_and_original_configuration_untouched(monkeypatch,tmp_path):
    original,temp,data=setup_env(monkeypatch,tmp_path)
    registry.configure()
    assert json.loads((original/'config.json').read_text())==data
    new=json.loads((temp/'noc-reviewed-registry-client/config.json').read_text())
    assert new=={'auths':{},'proxies':data['proxies']}
    assert (temp/'noc-reviewed-registry-client/config.json').stat().st_mode & 0o777==0o600
    assert 'synthetic-stale-credential' not in (tmp_path/'env').read_text()
    with pytest.raises(FileExistsError):registry.configure()


def test_not_available_on_operator_host(monkeypatch,tmp_path):
    setup_env(monkeypatch,tmp_path);monkeypatch.setenv('GITHUB_ACTIONS','false')
    with pytest.raises(RuntimeError,match='Disposable'):registry.configure()


def test_explicit_auth_failure_never_falls_back(monkeypatch,tmp_path):
    setup_env(monkeypatch,tmp_path)
    monkeypatch.setenv('NOC_DOCKERHUB_USER','synthetic');monkeypatch.setenv('NOC_DOCKERHUB_TOKEN','private-synthetic-token')
    calls=[]
    def run(args,**kw):calls.append((args,kw));return SimpleNamespace(returncode=1)
    monkeypatch.setattr(registry.subprocess,'run',run)
    with pytest.raises(RuntimeError,match='no anonymous fallback'):registry.configure()
    assert len(calls)==1 and calls[0][1]['input']==b'private-synthetic-token'
    assert 'private-synthetic-token' not in str(calls[0][0])
    assert not (tmp_path/'env').exists()


@pytest.mark.parametrize('messages,expected,delays',[
    ([b'429 too many requests\n',b'ok\n'],0,[15]),
    ([b'429 too many requests\n']*3,1,[15,30]),
    ([b'401 Unauthorized: incorrect username or password\n'],1,[]),
    ([b'digest mismatch\n'],1,[]),
    ([b'certificate signed by unknown authority\n'],1,[]),
])
def test_bounded_download_retry(monkeypatch,messages,expected,delays):
    pending=list(messages);waits=[]
    def popen(*args,**kw):
        msg=pending.pop(0)
        return SimpleNamespace(stdout=io.BytesIO(msg),wait=lambda:0 if msg==b'ok\n' else 1)
    monkeypatch.setattr(registry.subprocess,'Popen',popen)
    monkeypatch.setattr(registry.time,'sleep',waits.append)
    assert registry.docker(['pull','synthetic@sha256:'+'a'*64])==expected
    assert not pending and waits==delays
