"""Opt-in isolated support worker; never runs inside the monitoring scheduler."""

import sys
import time
import logging
import json
import os
import stat
import tempfile
from pathlib import Path

ROOT = Path(tempfile.gettempdir()) / "nwo-noc-support"
HEALTH = ROOT / "worker.json"


def private_root():
    ROOT.mkdir(mode=0o700, exist_ok=True)
    info = ROOT.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("Private owned worker runtime directory required")


def health():
    private_root()
    info = HEALTH.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("Invalid worker heartbeat")
    with os.fdopen(os.open(HEALTH, os.O_RDONLY | os.O_NOFOLLOW)) as stream:
        data = json.load(stream)
    if (
        not 0 <= time.time() - data["at"] < 15
        or type(data["pid"]) is not int
        or data["pid"] <= 1
    ):
        raise ValueError("Stale worker heartbeat")
    os.kill(data["pid"], 0)


if __name__ == "__main__" and "--health" in sys.argv:
    try:
        health()
    except Exception:
        raise SystemExit(1)
    raise SystemExit(0)

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.models import entities  # register canonical metadata
from .engine import process_one


def heartbeat():
    private_root()
    descriptor, filename = tempfile.mkstemp(prefix=".heartbeat-", dir=ROOT)
    try:
        with os.fdopen(descriptor, "w") as stream:
            json.dump({"at": time.time(), "pid": os.getpid()}, stream)
        os.replace(filename, HEALTH)
    finally:
        if os.path.exists(filename):
            os.unlink(filename)


def main():
    if (
        not settings.customer_support_enabled
        or not settings.customer_support_worker_enabled
    ):
        raise SystemExit("Support worker requires explicit configuration")
    from app.signup.crypto import master

    try:
        master()
    except (OSError, ValueError):
        raise SystemExit(
            "Support key unavailable; verify shared protected key configuration"
        ) from None
    engine = create_engine(
        settings.database_url,
        hide_parameters=True,
        pool_size=1,
        max_overflow=0,
        pool_timeout=1,
        connect_args={
            "connect_timeout": 3,
            "options": "-c statement_timeout=1000 -c lock_timeout=200",
        },
    )
    factory = sessionmaker(engine)
    while True:
        try:
            with factory.begin() as db:
                from .channels import policy, process_verification, process_inbound
                from .delivery import recover

                recover(db)
                row, cfg = policy(db)
                if row and cfg.enabled and not cfg.emergency_disabled:
                    process_verification(db)
                    process_inbound(db)
                    from .operations import dispatch
                    dispatch(db)
                language = None
                if settings.customer_support_delivery_fixture:
                    from .fixture_transport import language_provider

                    language = language_provider(cfg.ai_model)
                process_one(db, language_provider=language)
            from .delivery import run_one

            if settings.customer_support_delivery_fixture:
                from .fixture_transport import transports

                run_one(factory, fixture=True, transports=transports())
            else:
                run_one(factory)
            heartbeat()
        except Exception:
            # No SQL, contact data, prompts, credentials or exception strings.
            logging.getLogger("noc.support").warning(
                "Support processing unavailable; durable requests retained"
            )
        time.sleep(2)


if __name__ == "__main__":
    main()
