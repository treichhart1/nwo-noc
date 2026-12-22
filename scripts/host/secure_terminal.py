"""Controlling-terminal I/O without seekable streams or insecure password fallback."""
from contextlib import contextmanager
import getpass
import os
import warnings

from policy import Reject


@contextmanager
def terminal():
    # BufferedRandom (open(..., 'r+')) requires seeking, which a terminal cannot do.
    # Separate text streams also keep prompt output independent of buffered input.
    try:
        with open('/dev/tty', 'r', encoding='utf-8') as reader:
            with open('/dev/tty', 'w', encoding='utf-8', buffering=1) as writer:
                if not os.isatty(reader.fileno()) or not os.isatty(writer.fileno()):
                    raise Reject('A controlling interactive terminal is required')
                yield reader, writer
    except OSError:
        raise Reject('Cannot access the controlling terminal; run sudo bash install.sh directly in an interactive SSH terminal (ssh -t), not through a pipe or redirected session') from None


def require_terminal():
    with terminal():
        pass


def ask(reader, writer, prompt):
    writer.write(prompt + ': ')
    writer.flush()
    answer = reader.readline(1025)
    if not answer:
        raise Reject('Terminal input ended; no implicit authorization granted')
    if len(answer) > 1024 or not answer.endswith('\n'):
        raise Reject('Terminal response exceeds the supported input length')
    return answer.strip()


def secret(prompt):
    require_terminal()
    # getpass normally falls back to echoed stdin on terminal failure. Fail closed.
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except (getpass.GetPassWarning, EOFError, OSError):
            raise Reject('Secure password input unavailable; no echoed password fallback permitted') from None
