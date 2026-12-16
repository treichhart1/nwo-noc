"""Real controlling-PTY acceptance driver; synthetic inputs only, no secret output."""
import errno
import json
import os
import pty
import select
import signal
import subprocess
import time
from pathlib import Path


def interact(argv, answers, *, cwd=None, timeout=2400, secrets=(), evidence=None):
    """Wait for each actual prompt before answering; never pipe passwords to stdin."""
    started = time.monotonic()
    pid, fd = pty.fork()
    if pid == 0:
        if cwd is not None:
            os.chdir(cwd)
        os.execvp(str(argv[0]), [str(a) for a in argv])
    transcript = bytearray()
    next_answer = cursor = 0
    status = None
    failure = None
    try:
        while True:
            remaining = timeout - (time.monotonic() - started)
            if remaining <= 0:
                raise TimeoutError('Interactive installer deadline; last answered prompt index ' + str(next_answer))
            ready, _, _ = select.select([fd], [], [], min(remaining, .2))
            if not ready:
                continue
            try:
                data = os.read(fd, 8192)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                break
            if not data:
                break
            transcript.extend(data)
            if len(transcript) > 8 * 1024**2:
                raise ValueError('Bounded terminal transcript exceeded')
            if next_answer < len(answers):
                prompt, answer = answers[next_answer]
                position = transcript.find(prompt.encode(), cursor)
                if position >= 0:
                    cursor = position + len(prompt.encode())
                    os.write(fd, (answer + '\n').encode())
                    next_answer += 1
        _, status = os.waitpid(pid, 0)
    except BaseException as error:
        failure = error
    finally:
        if status is None:
            try:
                os.killpg(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                found, status = os.waitpid(pid, os.WNOHANG)
                if found:
                    break
                time.sleep(.05)
            else:
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                _, status = os.waitpid(pid, 0)
        os.close(fd)
    output = bytes(transcript)
    leaked = any(secret.encode() in output for secret in secrets)
    for secret in secrets:
        output = output.replace(secret.encode(), b'<REDACTED-SYNTHETIC-SECRET>')
    result = subprocess.CompletedProcess(argv, os.waitstatus_to_exitcode(status), output, b'')
    if evidence is not None:
        # Keep failed/partial dialogs as well as success. No raw secrets, argv,
        # environment or customer data enter the summary or shared job output.
        evidence = Path(evidence)
        for suffix, content in [('.log', output), ('.json', json.dumps({
            'controlling_terminal':True,'answered_prompts':next_answer,
            'expected_prompts':len(answers),'elapsed_seconds':round(time.monotonic()-started,3),
            'exit_code':result.returncode,'failure_type':type(failure).__name__ if failure else None,
            'password_output_detected':leaked}).encode())]:
            with os.fdopen(os.open(str(evidence)+suffix, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as stream:
                stream.write(content)
    if leaked:
        raise AssertionError('Interactive password appeared in terminal output; transcript withheld')
    if failure:
        raise failure
    if result.returncode == 0 and next_answer != len(answers):
        raise AssertionError('Installer exited without completing every required prompt')
    return result


def authorization_answers(reference, recipient, confirmation):
    return [
        ('Independent isolated-lab authorization reference', reference),
        ('Approved private SSH/VPN hostname', 'localhost'),
        ('Approved independent encrypted backup destination', 'synthetic independent VM recovery'),
        ('Public age backup recipient', recipient),
        *[('Confirm ' + key, 'YES') for key in (
            'isolated_lab_authorized', 'private_management_reviewed',
            'native_risks_reviewed', 'backup_custody_reviewed')],
        ('Type PREPARE ISOLATED LAB or INSTALL ISOLATED LAB', confirmation),
    ]
