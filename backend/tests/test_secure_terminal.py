"""Real controlling-terminal regressions for the operator's exact failed path."""
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/host'))
sys.path.insert(0, str(ROOT / 'tests/installer'))
import secure_terminal
from policy import Reject
from terminal_driver import interact, authorization_answers


def child(code):
    return [sys.executable, '-c', 'import sys; sys.path.insert(0,' + repr(str(ROOT / 'scripts/host')) + '); ' + code]


@pytest.mark.parametrize('action', ['prepare', 'install'])
def test_real_controlling_terminal_authorization_and_hidden_password(action):
    recipient = 'age1' + 'q' * 58
    secret = 'Synthetic-PTY-Only-Secret-952'
    confirmation = action.upper() + ' ISOLATED LAB'
    code = "import lab,secure_terminal; from types import SimpleNamespace; a=lab.authorization(SimpleNamespace(authorization_file=None,commit='a'*40,tree='b'*40,action=" + repr(action) + ")); s=secure_terminal.secret('Password test: '); assert len(s)>20; print('ACTUAL-TERMINAL-PASS',a['confirmation'])"
    answers = authorization_answers('Synthetic terminal regression', recipient, confirmation)
    result = interact(child(code), answers + [('Password test: ', secret)], secrets=(secret,), timeout=10)
    assert result.returncode == 0
    assert ('ACTUAL-TERMINAL-PASS ' + confirmation).encode() in result.stdout
    assert secret.encode() not in result.stdout


def test_terminal_absence_is_actionable_and_never_echoes_password():
    result = subprocess.run(child("import secure_terminal; secure_terminal.secret('Password: ')"),
                            capture_output=True, start_new_session=True, timeout=5)
    assert result.returncode != 0
    assert b'controlling terminal' in result.stderr
    assert b'Can not control echo' not in result.stderr


def test_getpass_cannot_fall_back_to_echo(monkeypatch):
    monkeypatch.setattr(secure_terminal, 'require_terminal', lambda: None)
    def fallback(prompt):
        import warnings
        warnings.warn('synthetic echo fallback', secure_terminal.getpass.GetPassWarning)
        pytest.fail('Echo fallback must not continue')
    monkeypatch.setattr(secure_terminal.getpass, 'getpass', fallback)
    with pytest.raises(Reject, match='no echoed password fallback'):
        secure_terminal.secret('Password: ')


@pytest.mark.parametrize('answer', ['', 'x' * 1025 + '\n'])
def test_terminal_eof_and_oversize_do_not_authorize(answer):
    import io
    with pytest.raises(Reject):
        secure_terminal.ask(io.StringIO(answer), io.StringIO(), 'Review')


def test_declined_real_authorization_fails_closed():
    answers = authorization_answers('Synthetic declined review', 'age1' + 'q' * 58, 'INSTALL ISOLATED LAB')
    answers[4] = (answers[4][0], 'NO')
    result = interact(child("import lab; from types import SimpleNamespace; lab.authorization(SimpleNamespace(authorization_file=None,commit='a'*40,tree='b'*40,action='install'))"), answers, timeout=10)
    assert result.returncode != 0
    assert b'Explicit isolated-lab' in result.stdout


def test_interrupted_pty_retains_private_progress_and_reaps_child(tmp_path):
    import json
    prefix=tmp_path/'interrupted'
    with pytest.raises(TimeoutError,match='last answered prompt index 1'):
        interact(child("import time; input('Start: '); time.sleep(30)"),
                 [('Start: ', 'synthetic')],timeout=.5,evidence=prefix)
    report=json.loads(prefix.with_suffix('.json').read_text())
    assert report['answered_prompts']==1 and report['failure_type']=='TimeoutError'
    assert report['exit_code']!=0
    assert prefix.with_suffix('.log').stat().st_mode & 0o077 == 0


def test_build_failure_classification_never_returns_raw_log():
    from guided_controller import failure_flags
    canary='PRIVATE-CREDENTIAL-CANARY'
    result=failure_flags('failed to solve: 401 Unauthorized: incorrect username or password '+canary)
    assert result['registry_auth'] and result['docker_build']
    assert canary not in str(result) and all(type(v) is bool for v in result.values())


def test_build_diagnostics_are_encrypted_and_exclude_credentials_files(tmp_path,monkeypatch):
    import tarfile
    from guided_controller import retain_private_build_diagnostics
    prepared=tmp_path/'prepared';prepared.mkdir();retained=tmp_path/'retained';retained.mkdir()
    (prepared/'build-backend.log').write_text('SYNTHETIC-PRIVATE-BUILD-DIAGNOSTIC')
    (prepared/'private.env').write_text('MUST-NOT-BE-IN-ARCHIVE')
    key=tmp_path/'test.key';cert=tmp_path/'test.crt'
    subprocess.run(['openssl','req','-new','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=synthetic-diagnostic',
                    '-keyout',str(key),'-out',str(cert)],check=True,capture_output=True)
    meta=retain_private_build_diagnostics(prepared,tmp_path,retained,cert)
    encrypted=retained/'private-build-diagnostics.cms'
    assert b'SYNTHETIC-PRIVATE' not in encrypted.read_bytes()
    assert meta['private_key_on_runner'] is False and meta['files']==1
    recovered=tmp_path/'recovered.tar'
    subprocess.run(['openssl','cms','-decrypt','-binary','-inform','DER','-in',str(encrypted),'-inkey',str(key),'-out',str(recovered)],check=True,capture_output=True)
    with tarfile.open(recovered) as archive:
        assert archive.getnames()==['build-backend.log']
        assert archive.extractfile('build-backend.log').read()==b'SYNTHETIC-PRIVATE-BUILD-DIAGNOSTIC'
    import private_diagnostics
    root=tmp_path/'source';public=root/'docs/release/NOC-140F/DIAGNOSTIC-RECIPIENT.pem'
    public.parent.mkdir(parents=True);public.write_bytes(cert.read_bytes())
    monkeypatch.setattr(private_diagnostics,'ROOT',root)
    summary=private_diagnostics.retain(retained,tmp_path/'private-output',b'SYNTHETIC-PRIVATE-COMMAND',b'synthetic apt exit100')
    ciphertext=retained/summary['ciphertext'];assert b'SYNTHETIC-PRIVATE-COMMAND' not in ciphertext.read_bytes()
    decoded=tmp_path/'command-output.log'
    subprocess.run(['openssl','cms','-decrypt','-binary','-inform','DER','-in',str(ciphertext),'-inkey',str(key),'-out',str(decoded)],check=True,capture_output=True)
    assert b'SYNTHETIC-PRIVATE-COMMAND' in decoded.read_bytes()
    corrupted=tmp_path/'tampered.cms';raw=bytearray(ciphertext.read_bytes());raw[-1]^=1;corrupted.write_bytes(raw)
    rejected=subprocess.run(['openssl','cms','-decrypt','-binary','-inform','DER','-in',str(corrupted),'-inkey',str(key),'-out',str(tmp_path/'rejected.log')],capture_output=True)
    assert rejected.returncode!=0
