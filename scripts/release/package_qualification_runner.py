"""Reproducible review-only runner kit. Never a qualified application release."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[2]


def build(output):
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True, timeout=30):
        raise ValueError('Clean reviewed checkout required')
    manifest = {'purpose': 'UNQUALIFIED OFFLINE TEST RUNNER KIT', 'production_authorized': False,
                'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, timeout=30).strip(),
                'source_tree': subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=ROOT, text=True, timeout=30).strip(),
                'repository': 'treichhart1/nwo-noc', 'requires_complete_reviewed_checkout': True,
                'contains_images_credentials_or_production_signature': False}
    paths = sorted(set(ROOT.glob('scripts/release/*.py')) | set(ROOT.glob('deploy/qualification/*')) |
                   set(p for p in (ROOT/'docs/release/NOC-140C').glob('*.md')) |
                   set(p for p in (ROOT/'docs/release/NOC-140E').glob('*.md')) |
                   set(p for p in (ROOT/'docs/release/NOC-140F').glob('*.md')) |
                   set(p for p in (ROOT/'docs/release/NOC-140F').glob('*.json')) |
                   set(p for p in (ROOT/'docs/release/NOC-140E').glob('*.json')))
    entries = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in paths if p.is_file()}
    entries['SOURCE.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
    entries['SHA256SUMS'] = ''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(entries.items())).encode()
    output.mkdir(parents=True, exist_ok=True)
    target = output/'noc140c-qualification-runner-review-only.tar.gz'
    with target.open('wb') as stream, gzip.GzipFile(fileobj=stream, mode='wb', mtime=0, filename='') as compressed:
        with tarfile.open(fileobj=compressed, mode='w') as archive:
            for name, content in sorted(entries.items()):
                info=tarfile.TarInfo('noc140c-qualification-runner/'+name)
                info.size=len(content);info.mode=0o644;info.mtime=0
                archive.addfile(info, io.BytesIO(content))
    checksum=hashlib.sha256(target.read_bytes()).hexdigest()
    (output/'SHA256SUMS').write_text(checksum+'  '+target.name+'\n')
    print(json.dumps({**manifest, 'artifact': str(target), 'sha256': checksum, 'files': len(entries)}))
    return target


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output', type=Path, required=True)
    build(p.parse_args().output)
