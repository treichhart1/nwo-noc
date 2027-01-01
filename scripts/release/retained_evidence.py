"""Verified copies of old GitHub artifacts that CI still compares against.

GitHub deletes the originals from 2027-02-21. Each copy must match the recorded
size and SHA-256 before it is used; callers keep their own content checks.
"""
import argparse
import hashlib
import json
from pathlib import Path

RETAINED = Path(__file__).resolve().parents[2] / 'docs/release/retained-artifacts'


def retained(artifact_id, output, *, directory=RETAINED):
    rows = [r for r in json.loads((directory / 'MANIFEST.json').read_text())['artifacts'] if r['id'] == artifact_id]
    if len(rows) != 1:
        raise ValueError('Artifact is not in the retained manifest')
    source = directory / f'{artifact_id}.zip'
    if source.is_symlink() or not source.is_file():
        raise ValueError('Retained artifact missing')
    raw = source.read_bytes()
    if len(raw) != rows[0]['size_in_bytes'] or hashlib.sha256(raw).hexdigest() != rows[0]['sha256']:
        raise ValueError('Retained artifact digest/size mismatch')
    with output.open('xb') as stream:
        stream.write(raw)
    return rows[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    row = retained(args.artifact, args.output)
    print(f"Artifact {row['id']}: retained copy verified, SHA-256 {row['sha256']}")
