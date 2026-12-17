"""Record unsigned CI build provenance; not a production signature/attestation."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1])
summary = json.loads((root / 'summary.json').read_text())
review_path=Path('docs/release/NOC-140/PRODUCTION-BLOCKERS.json')
if not review_path.exists():
    review_path=Path('docs/release/NOC-139/PRODUCTION-BLOCKERS.json')
if not review_path.exists():
    review_path=Path('docs/release/NOC-138A/PRODUCTION-BLOCKERS.json')
if not review_path.exists():
    review_path=Path('docs/release/NOC-138/PRODUCTION-BLOCKERS.json')
if not review_path.exists():
    review_path=Path('docs/release/NOC-120/REMAINING-BLOCKERS.json')
record = {
    'format': 1,
    'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
    'source_tree': subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], text=True).strip(),
    'builder': 'GitHub Actions ubuntu-24.04' if os.environ.get('GITHUB_ACTIONS')=='true' else 'local-unverified',
    'invocation_id': 'https://github.com/treichhart1/nwo-noc/actions/runs/' + os.environ.get('GITHUB_RUN_ID', 'local-unverified'),
    'subjects': {r['reference']: r['image_id'] for r in summary},
    'materials': list(json.loads(Path('deploy/image-lock.json').read_text())['images'].values()),
    'source_files': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path('backend/Dockerfile'), Path('backend/ubuntu-apt.sh'), Path('backend/requirements.lock'), Path('frontend/Dockerfile'), Path('frontend/package-lock.json'), Path('deploy/Dockerfile.postgres'), Path('deploy/Dockerfile.redis'), Path('deploy/redis-runtime-check.sh')]},
    'retained_reports': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob('*.json'))},
    'risk_review': {'reference':str(review_path),'sha256':hashlib.sha256(review_path.read_bytes()).hexdigest(), 'open_blockers': [r['id'] for r in json.loads(review_path.read_text())['rows'] if r['status'] != 'PASS']},
    'scope': 'Unsigned CI record of local immutable config IDs; production publisher must supply registry digests/RepoDigests, independently reviewed evidence envelopes and detached Ed25519 approval. No signing key or release authorization generated.',
}
(root / 'build-provenance.json').write_text(json.dumps(record, indent=2) + '\n')
