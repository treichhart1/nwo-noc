"""Fail-closed controller handshake: unchanged short support fixture per timed depth.

No Docker socket or controller privilege enters the monitoring container. Each
independent experiment retains its own support DB and complete outcome evidence.
"""

import json
import os
import selectors
import subprocess
import tempfile
import time

DEPTHS = (0, 60, 100, 1000, 2000)


def stream(args, start, finish, *, timeout=7200):
    reports = []
    expected = 0
    active = None
    deadline = time.monotonic() + timeout
    pending = b""
    failure = None
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            bufsize=0,
        )
        selector = selectors.DefaultSelector()
        selector.register(proc.stdout, selectors.EVENT_READ)
        try:
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(
                        "Mature diagnostic exceeded original subprocess bound"
                    )
                for key, _ in selector.select(min(30, remaining)):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    pending += chunk
                    while b"\n" in pending:
                        line, pending = pending.split(b"\n", 1)
                        if not line.strip():
                            continue
                        item = json.loads(line)
                        phase = item.get("mature_support_phase")
                        if phase:
                            if (
                                expected >= len(DEPTHS)
                                or item.get("depth") != DEPTHS[expected]
                            ):
                                raise ValueError("Unexpected mature support depth")
                            if phase == "ready" and active is None:
                                active = start(DEPTHS[expected])
                            elif (
                                phase == "complete"
                                and active is not None
                                and len(reports) == expected + 1
                            ):
                                owned = active
                                active = None
                                finish(DEPTHS[expected], owned)
                                expected += 1
                            else:
                                raise ValueError("Invalid mature support handshake")
                            proc.stdin.write(b"CONTINUE\n")
                            proc.stdin.flush()
                        else:
                            if (
                                active is None
                                or len(reports) != expected
                                or item.get("seed_samples_per_device")
                                != DEPTHS[expected]
                            ):
                                raise ValueError("Unbound mature measurement report")
                            reports.append(line.decode())
            proc.wait(timeout=max(1, deadline - time.monotonic()))
            if pending.strip() or expected != len(DEPTHS):
                raise ValueError("Incomplete mature support frames")
        except Exception as exc:
            failure = type(exc).__name__ + ": " + str(exc)
        finally:
            selector.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if active is not None:
                try:
                    finish(DEPTHS[expected], active)
                except Exception:
                    failure = "Incomplete support cleanup evidence"
        errors.seek(0)
        return subprocess.CompletedProcess(
            args,
            1 if failure else proc.returncode,
            "\n".join(reports) + "\n",
            errors.read().decode(errors="replace")
            + ("\n" + failure if failure else ""),
        )
