"""Offline source/evidence lab package. Never signs, publishes or approves a release."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"host"))
from lab import audit_json
from integration_manifest import migration_inventory

VERSION = 'noc-140f-unqualified'
BASELINE = 'b01514ff4a119005a1967dc710d8dc83e3c9a96c'
REQUIRED = ('install.sh','upgrade.sh','verify.sh','backend/ubuntu-apt.sh','scripts/host/lab.py','scripts/host/preflight.py',
            'scripts/host/manager.py','deploy/compose.isolated.yml','deploy/image-lock.json',
            'scripts/release/package_install.sh','scripts/release/bootstrap-ubuntu.sh',
            'docs/audits/NOC-110-pr-snapshot.json')


def git(root, *args):
    return subprocess.check_output(['/usr/bin/git','-c',f'safe.directory={root}','-c','protocol.allow=never','-C',str(root),*args], timeout=180)


def source_bundle(root, target, originals):
    """Only candidate plus explicitly required audit objects; no source ref edits."""
    candidate=git(root,'rev-parse','HEAD').decode().strip()
    for commit in originals:
        if len(commit)!=40 or any(c not in '0123456789abcdef' for c in commit):
            raise ValueError('Exact reviewed audit commit required')
        git(root,'cat-file','-e',commit+'^{commit}')
    objects=git(root,'rev-parse','--path-format=absolute','--git-path','objects').decode().strip()
    if '\n' in objects:raise ValueError('Unsupported Git object-directory path')
    # Local read-only alternates are used only while generating the self-contained
    # bundle. It advertises named heads so clones retain the audit objects across
    # later GC; neither source refs nor candidate ancestry are changed.
    with tempfile.TemporaryDirectory(prefix='noc-reviewed-history-',dir=target.parent) as temp:
        bare=Path(temp)/'repo.git'
        git(root,'init','--bare','--quiet',str(bare))
        (bare/'objects/info/alternates').write_text(objects+'\n')
        selected=['refs/heads/noc-reviewed-candidate']
        git(root,'--git-dir='+str(bare),'update-ref',selected[0],candidate)
        git(root,'--git-dir='+str(bare),'symbolic-ref','HEAD',selected[0])
        for number,commit in enumerate(originals,1):
            ref='refs/heads/noc-required-audit-'+str(number)
            git(root,'--git-dir='+str(bare),'update-ref',ref,commit);selected.append(ref)
        git(root,'--git-dir='+str(bare),'-c','pack.threads=1','bundle','create',str(target),'HEAD',*selected)


def evidence_files(folder, commit, tree, *, required_images=frozenset()):
    """Exact-source provenance, complete supplied SPDX and unsuppressed scan summaries."""
    for name in ("pip-audit.json", "npm-audit.json"):
        matches=list(folder.rglob(name))
        if not matches:raise ValueError("Complete dependency audit required")
        for path in matches:audit_json(path)
    files={}; sboms=[]; provenance=[]; summaries=[]; indexes=[]; source_sbom=False
    for p in sorted(folder.rglob('*')):
        if p.is_symlink():raise ValueError('Evidence symlink rejected')
        if not p.is_file():continue
        if p.suffix not in {'.json','.txt','.csv','.md','.sha256'}:continue
        if p.stat().st_size>64*1024**2:raise ValueError('Oversized evidence')
        raw=p.read_bytes(); files['evidence/'+p.relative_to(folder).as_posix()]=raw
        if p.suffix!='.json':continue
        historical=any(part.startswith('baseline-') for part in p.relative_to(folder).parts)
        value=json.loads(raw)
        if isinstance(value,dict) and value.get('spdxVersion')=='SPDX-2.3' and value.get('packages') and not historical:
            sboms.append(p.name)
            if p.name=='source-locks.spdx.json':source_sbom=True
        if historical:continue
        if p.name=='sbom-index.json':
            for row in value:
                for key in ('scan','sbom'):
                    name=row[key]
                    if Path(name).name!=name:raise ValueError('Unsafe SPDX index path')
                    raw_indexed=(p.parent/name).read_bytes()
                    if hashlib.sha256(raw_indexed).hexdigest()!=row[key+'_sha256']:raise ValueError('Altered scan/SPDX')
                scan=json.loads((p.parent/row['scan']).read_bytes())
                if scan.get('Metadata',{}).get('ImageID')!=row['image_id'] or not isinstance(scan.get('Results'),list):raise ValueError('Invalid raw scan identity/results')
                findings=[v for result in scan['Results'] for v in result.get('Vulnerabilities',[])]
                current=json.loads((p.parent/'summary.json').read_bytes())
                match=next((v for v in current if v['image_id']==row['image_id']),None)
                if match is None or match.get('total')!=len(findings) or any(v.get('Severity') in {'HIGH','CRITICAL'} for v in findings):raise ValueError('Raw findings disagree with candidate security summary')
            indexes.append(value)
        if p.name=='build-provenance.json':
            if value.get('source_commit')!=commit or value.get('source_tree')!=tree:raise ValueError('Mismatched source provenance')
            provenance.append(value)
        if p.name=='summary.json' and isinstance(value,list) and value and all(isinstance(r,dict) and 'image_id' in r for r in value):
            if any(r.get('high')!=0 or r.get('critical')!=0 or r.get('status')!='PASS' for r in value):raise ValueError('Unreviewed HIGH/CRITICAL or incomplete scan summary')
            summaries.extend(value)
    if len(sboms)<5 or not source_sbom or not provenance or not summaries:raise ValueError('Complete source/four-image SPDX, provenance and scans required')
    # Native-image provenance binds four immutable app/database/cache subjects.
    if not any(len(p.get('subjects',{}))==4 and any({r['image_id'] for r in idx}==set(p['subjects'].values()) for idx in indexes) for p in provenance):raise ValueError('Four-image provenance/SPDX coverage required')
    indexed={r['image_id'] for index in indexes for r in index}
    proven={identity for p in provenance for identity in p.get('subjects',{}).values()}
    if not set(required_images) <= indexed & proven:raise ValueError('Diagnostic image lacks exact scanned SPDX and source provenance')
    if sum(map(len,files.values()))>256*1024**2:raise ValueError('Evidence budget exceeded')
    return files,sorted(sboms),summaries


def performance_status(proof, timing):
    """State plainly what the package proves about speed. Shared runners never qualify it."""
    status={'status':'NOT QUALIFIED','authority':'Dedicated Ubuntu 24.04 host that passes qualification_preflight.py',
            'policy':'docs/release/PERFORMANCE-POLICY.md','outstanding':['original','combined','six-hour'],
            'shared_runner_diagnostics':timing or 'NOT PROVIDED'}
    if proof is not None:status.update(status='HOST RESULTS VERIFIED; OWNER REVIEW REQUIRED',outstanding=['owner review and acceptance'])
    return status


def timing_diagnostics(folder):
    """Recompute both recorded shared-runner results from their raw reports; failures stay included."""
    from shared_runner_timing import GATES,OVER,REPORTS,record
    rows=[]
    for profile in GATES:
        stored=json.loads((folder/f'timing-{profile}.json').read_text())
        if stored!=record(folder/REPORTS[profile],profile,1 if stored['timing']==OVER else 0):raise ValueError('Shared-runner diagnostic does not match its report')
        rows.append(stored)
    return rows


def assemble(root, evidence, output, *, qualification=None, timing=None):
    root=root.resolve()
    if git(root,'rev-parse','--is-shallow-repository').strip()!=b'false':raise ValueError('Full source history required; shallow checkout rejected')
    try:git(root,'merge-base','--is-ancestor',BASELINE,'HEAD')
    except subprocess.CalledProcessError:raise ValueError('Reviewed NOC source ancestry required') from None
    if output.exists() or output.is_symlink():raise ValueError('Preserve existing package output')
    if output.resolve().is_relative_to(root):raise ValueError('Output must be outside clean source')
    if git(root,'status','--porcelain','--untracked-files=all').strip():raise ValueError('Clean reviewed source required')
    commit=git(root,'rev-parse','HEAD').decode().strip();tree=git(root,'rev-parse','HEAD^{tree}').decode().strip()
    migrations={name:git(root,'show',commit+':'+name).decode() for name in git(root,'ls-tree','-r','--name-only',commit,'--','backend/alembic/versions').decode().splitlines() if name.endswith('.py')}
    head=migration_inventory(sources=migrations)[-1]['revision']
    tracked=set(git(root,'ls-files').decode().splitlines())
    if not set(REQUIRED)<=tracked:raise ValueError('Incomplete installer source')
    version=VERSION
    proof=None
    if qualification is not None:
        from collect_qualification import REPORTS,validate
        proof=json.loads(qualification.read_text());validate(proof,commit)
        if any(proof[k].get('source_tree')!=tree for k in REPORTS):raise ValueError('Host evidence source tree mismatch')
        version='noc-140-rc.2'
    required_images={proof[mode][role] for mode in REPORTS for role in ("backend","postgres")} if proof is not None else set()
    diagnostics=timing_diagnostics(timing) if timing is not None else None
    required_images|={row[role] for row in diagnostics or [] for role in ("backend","postgres")}
    files,sboms,summaries=evidence_files(evidence,commit,tree,required_images=required_images)
    if proof is not None:
        files['qualification.json']=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode()
    manifest={'format':1,'version':version,'archive':f'nwo-noc-{version}-{commit[:12]}.tar.gz','purpose':'controlled-test candidate','production_authorized':False,
              'performance_qualification':performance_status(proof,diagnostics),
              'repository':'treichhart1/nwo-noc','commit':commit,'tree':tree,'migration_head':head,
              'build_material_image_references':json.loads((root/'deploy/image-lock.json').read_text()),
              'tested_runtime_image_identities':[{'image_id':r['image_id'],'high':r['high'],'critical':r['critical'],'total':r['total']} for r in summaries],
              'sboms':sboms,'images_included':False,
              'requirements':'Operator authorizes isolated lab separately; existing guided preparation builds and audits images. CI identities are evidence, not pullable approved registry releases. Production signatures/approvals remain mandatory.',
              'git_version':git(root,'--version').decode().strip()}
    # The required integration audit compares PR86's non-ancestor original with
    # its reviewed replay. HEAD ancestry alone cannot supply that object.
    snapshot=json.loads((root/'docs/audits/NOC-110-pr-snapshot.json').read_text())
    originals=[p['sha'] for p in snapshot['pull_requests'] if p['number']==86]
    if len(originals)!=1:raise ValueError('Exactly one reviewed PR86 audit reference required')
    manifest['required_audit_commits']=originals
    output.mkdir(parents=True,mode=0o700)
    bundle=output/'source.bundle'
    source_bundle(root,bundle,originals)
    files['source.bundle']=bundle.read_bytes();bundle.unlink()
    files['install.sh']=(root/'scripts/release/package_install.sh').read_bytes()
    files['bootstrap-ubuntu.sh']=(root/'scripts/release/bootstrap-ubuntu.sh').read_bytes()
    files['ubuntu-apt.sh']=(root/'backend/ubuntu-apt.sh').read_bytes()
    files['CANDIDATE.json']=(json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode()
    files['START-HERE.md']=f'''# {version} — controlled test only

Source: {commit}\nTree: {tree}\nProduction authorization: NO.
Performance: {manifest['performance_qualification']['status']}. Timings from shared CI runners are diagnostics only; see docs/release/PERFORMANCE-POLICY.md.

Verify the independently reviewed outer SHA256 first, extract without root, then:

After review and separate isolated-lab authorization, the archive supports one
interactive installation command. It verifies this inventory and exact bundled
source, preserves existing installations/evidence, and delegates to the existing
guided installer with separate preparation/install approvals:

```sh
sudo bash install.sh
```

This never selects production mode. For read-only inspection before that command:

```sh
sha256sum -c CONTENTS.sha256
git clone --no-checkout ./source.bundle ./source
git -C source checkout --detach {commit}
git -C source rev-parse HEAD HEAD^{{tree}}
cd source
python3 scripts/host/preflight.py --json
python3 scripts/host/lab.py plan --commit {commit} --tree {tree}
```

Read docs/release/NOC-143/INSTALL-VM106.md, docs/release/NOC-140F/INSTALLATION.md and the existing handbook before any separately authorized future preparation/installation. The bundle retains only the candidate and explicitly required non-ancestor integration audit history, without merging alternative branches. Unqualified artifacts are review-only. No automatic host changes. This package contains source/history, templates, migration history, complete supplied SBOM/scan evidence and utilities; images are not shipped or approved. Legal, vendor-native risks, VPN/MFA, production signing, hardware/provider and physical off-site recovery acceptance remain open. Checksums are integrity, not authentication or production approval. No production signing keys exist in this package.
'''.encode()
    files['CONTENTS.sha256']=''.join(hashlib.sha256(raw).hexdigest()+'  '+name+'\n' for name,raw in sorted(files.items())).encode()
    archive=output/manifest['archive']
    with archive.open('xb') as target:
        with gzip.GzipFile(filename='',mode='wb',fileobj=target,mtime=0) as compressed:
            with tarfile.open(fileobj=compressed,mode='w') as tar:
                for name,raw in sorted(files.items()):
                    info=tarfile.TarInfo('nwo-noc-'+version+'/'+name);info.size=len(raw);info.mode=0o644;info.mtime=0
                    tar.addfile(info,io.BytesIO(raw))
    (output/'SHA256SUMS').write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n')
    (output/'CANDIDATE.json').write_bytes(files['CANDIDATE.json'])
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--qualification',type=Path,help='Authenticated two-workflow first-attempt13/13 evidence; only then prepare rc.2')
    parser.add_argument('--shared-runner-timing',type=Path,help='Folder with both CI monitoring reports and their recorded diagnostics; required by the CI release job')
    a=parser.parse_args();m=assemble(a.source,a.evidence,a.output,qualification=a.qualification,timing=a.shared_runner_timing)
    print(json.dumps({'version':m['version'],'commit':m['commit'],'tree':m['tree'],'production_authorized':False,'performance':m['performance_qualification']['status'],'archive_sha256':(a.output/'SHA256SUMS').read_text().split()[0]}))
