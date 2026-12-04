"""Bounded read-only retries for transient GitHub artifact transport failures.

This does not verify evidence: callers must retain their existing pinned digest
and content checks. A partial response is never promoted to the requested file.
"""
import argparse
from pathlib import Path
import re
import subprocess
import time


def download(artifact_id, output, *, attempts=3, run=subprocess.run, pause=time.sleep):
    if not isinstance(artifact_id, int) or isinstance(artifact_id, bool) or artifact_id <= 0:
        raise ValueError('Positive artifact identifier required')
    if attempts not in range(1, 4):
        raise ValueError('At most three transport attempts permitted')
    if output.exists():
        raise ValueError('Refusing to overwrite existing evidence')
    partial = output.with_name(output.name + '.partial')
    if partial.exists():
        raise ValueError('Preserve existing partial evidence before retrying')
    for attempt in range(1, attempts + 1):
        retryable = False
        try:
            with partial.open('xb') as stream:
                result = run(['gh', 'api', f'repos/treichhart1/nwo-noc/actions/artifacts/{artifact_id}/zip'],
                             stdout=stream, stderr=subprocess.PIPE, timeout=120, check=False)
            if result.returncode == 0:
                if not partial.stat().st_size:
                    raise ValueError('Empty artifact response')
                output.hardlink_to(partial)
                return
            # Never print raw errors: redirect URLs may carry temporary tokens.
            match = re.search(rb'HTTP (\d{3})\b', result.stderr or b'')
            status = int(match[1]) if match else None
            retryable = status == 429 or status is not None and 500 <= status < 600
            reason = f'HTTP {status}' if status else 'non-HTTP transfer failure'
        except subprocess.TimeoutExpired:
            retryable, reason = True, 'transfer timeout'
        finally:
            if partial.exists():
                partial.unlink()
        print(f'Artifact {artifact_id}: attempt {attempt}/{attempts}: {reason}', flush=True)
        if not retryable or attempt == attempts:
            raise RuntimeError(f'Artifact {artifact_id} download failed closed: {reason}')
        pause(attempt * 5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    download(args.artifact, args.output)
