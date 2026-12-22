"""Deterministic one-file isolated-VM helper; requires completed final CI review."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import zipfile
import operator_vm

ROOT=Path(__file__).resolve().parents[2]


def build(artifact,review_path,output,backend,postgres):
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():raise ValueError('Clean reviewed source required')
    source=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=ROOT,text=True).strip()
    raw=Path(artifact).read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=[n for n in z.namelist() if n.endswith('noc140c-qualification-runner-review-only.tar.gz')]
        if len(names)!=1 or z.getinfo(names[0]).file_size>2*1024**2:raise ValueError('Expected bounded runner artifact')
        tar=z.read(names[0])
    with tarfile.open(fileobj=io.BytesIO(tar),mode='r:gz') as archive:
        info=json.load(archive.extractfile('noc140c-qualification-runner/SOURCE.json'))
    if info['source_commit']!=source or info['source_tree']!=tree or info['production_authorized'] is not False:raise ValueError('Kit/source mismatch')
    review=json.loads(Path(review_path).read_text())
    config={'source':source,'tree':tree,'kit_zip':hashlib.sha256(raw).hexdigest(),'kit_tar':hashlib.sha256(tar).hexdigest(),
            'backend':backend,'postgres':postgres,'runs':sorted({j['run_id'] for j in review['jobs']})}
    # Validate the exact config, manifest inventory and all26 CI conclusions before
    # publishing anything. Temporary in-memory bundle has no executable mode.
    memory=io.BytesIO()
    with zipfile.ZipFile(memory,'w') as z:z.writestr('BUNDLE.json',json.dumps(config))
    operator_vm.configure(memory)
    operator_vm.review_ready(review)
    contents=operator_vm.verify_kit(raw)
    for name,data in contents.items():
        if name not in ('SOURCE.json','SHA256SUMS') and (ROOT/name).read_bytes()!=data:raise ValueError('Runner/source content differs')
    files={'__main__.py':Path(operator_vm.__file__).read_bytes(),'BUNDLE.json':(json.dumps(config,sort_keys=True,indent=2)+'\n').encode(),
           'CI-REVIEW.json':(json.dumps(review,sort_keys=True,indent=2)+'\n').encode(),'runner-artifact.zip':raw,
           'NOTICE.txt':b'UNQUALIFIED ISOLATED TEST HELPER. One ProfileA only; no production authorization, matrix or approved rc.2. Preserve all evidence.\n'}
    with open(output,'xb') as stream:
        stream.write(b'#!/usr/bin/env python3\n')
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for name,data in sorted(files.items()):
                member=zipfile.ZipInfo(name,(1980,1,1,0,0,0));member.compress_type=zipfile.ZIP_DEFLATED;member.external_attr=0o100600<<16;z.writestr(member,data)
    return hashlib.sha256(Path(output).read_bytes()).hexdigest()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact',type=Path,required=True);parser.add_argument('--review',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--backend',default=operator_vm.BACKEND);parser.add_argument('--postgres',default=operator_vm.POSTGRES)
    args=parser.parse_args()
    print(build(args.artifact,args.review,args.output,args.backend,args.postgres))
