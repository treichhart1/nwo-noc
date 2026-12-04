"""Retries transport only; archive digests and acceptance remain separate gates."""
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/release'))
from download_evidence import download


def test_transient_failure_never_promotes_partial_data(tmp_path, capsys):
    output=tmp_path/'evidence.zip'; calls=[]; delays=[]
    def run(command, **kwargs):
        calls.append(command)
        kwargs['stdout'].write(b'partial' if len(calls)==1 else b'complete')
        assert not output.exists()
        return SimpleNamespace(returncode=int(len(calls)==1), stderr=b'gh: HTTP 503 secret-token')
    download(123,output,run=run,pause=delays.append)
    assert output.read_bytes()==b'complete' and len(calls)==2 and delays==[5]
    assert 'secret-token' not in capsys.readouterr().out


@pytest.mark.parametrize('code,attempts',[(403,1),(404,1),(429,3),(503,3)])
def test_failed_transfer_is_bounded_and_fail_closed(tmp_path,code,attempts):
    output=tmp_path/'evidence.zip'; calls=[]
    def run(command,**kwargs):
        calls.append(command);kwargs['stdout'].write(b'not verified evidence')
        return SimpleNamespace(returncode=1,stderr=f'gh: HTTP {code}'.encode())
    with pytest.raises(RuntimeError,match='failed closed'):
        download(123,output,run=run,pause=lambda _:None)
    assert len(calls)==attempts and not output.exists() and not list(tmp_path.iterdir())


def test_existing_evidence_is_never_overwritten(tmp_path):
    output=tmp_path/'evidence.zip';output.write_bytes(b'original')
    with pytest.raises(ValueError,match='overwrite'):download(123,output)
    assert output.read_bytes()==b'original'


def test_existing_partial_is_preserved(tmp_path):
    output=tmp_path/'evidence.zip';partial=tmp_path/'evidence.zip.partial';partial.write_bytes(b'original')
    with pytest.raises(ValueError,match='partial'):download(123,output)
    assert partial.read_bytes()==b'original'


def test_timeout_is_bounded(tmp_path):
    import subprocess
    calls=[]
    def run(command,**kwargs):
        calls.append(command)
        raise subprocess.TimeoutExpired(command,120)
    with pytest.raises(RuntimeError,match='timeout'):
        download(123,tmp_path/'evidence.zip',run=run,pause=lambda _:None)
    assert len(calls)==3 and not list(tmp_path.iterdir())


def test_empty_success_is_rejected(tmp_path):
    with pytest.raises(ValueError,match='Empty'):
        download(123,tmp_path/'evidence.zip',run=lambda *a,**kw:SimpleNamespace(returncode=0))
    assert not list(tmp_path.iterdir())
