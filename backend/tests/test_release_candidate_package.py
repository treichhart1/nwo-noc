"""Source-history packaging is not production approval."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tarfile
import pytest
spec=importlib.util.spec_from_file_location('candidate_package',Path(__file__).resolve().parents[2]/'scripts/release/package_candidate.py')
pkg=importlib.util.module_from_spec(spec);spec.loader.exec_module(pkg)


def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL).decode().strip()


@pytest.fixture
def fixture(tmp_path,monkeypatch):
    root=tmp_path/'repo';root.mkdir();git(root,'init','-q')
    for name in pkg.REQUIRED:
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('{}' if name.endswith('.json') else 'synthetic fixture\n')
    for source in (Path(__file__).resolve().parents[1]/'alembic/versions').glob('*.py'):
        p=root/'backend/alembic/versions'/source.name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(source.read_bytes())
    git(root,'add','.');git(root,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','fixture')
    original=git(root,'rev-parse','HEAD')
    (root/'docs/audits/NOC-110-pr-snapshot.json').write_text(json.dumps({'pull_requests':[{'number':86,'sha':original}]}))
    git(root,'add','.');git(root,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','reviewed audit reference')
    monkeypatch.setattr(pkg,'BASELINE',git(root,'rev-parse','HEAD'))
    evidence=tmp_path/'evidence';evidence.mkdir();images=evidence/'images';images.mkdir()
    doc={'spdxVersion':'SPDX-2.3','packages':[{'name':'synthetic','licenseDeclared':'NOASSERTION'}]}
    (evidence/'source-locks.spdx.json').write_text(json.dumps(doc));subjects={};index=[];summary=[]
    (evidence/'pip-audit.json').write_text(json.dumps({'dependencies':[{'name':'synthetic','vulns':[]}]}))
    (evidence/'npm-audit.json').write_text(json.dumps({'metadata':{'vulnerabilities':dict.fromkeys(['info','low','moderate','high','critical','total'],0)}}))
    for i,role in enumerate(['backend','frontend','postgres','redis']):
        identity='sha256:'+str(i)*64;subjects[role]=identity
        scan=f'image-{i}.json';sbom=f'sbom-image-{i}.spdx.json'
        (images/scan).write_text(json.dumps({'Metadata':{'ImageID':identity},'Results':[]}));(images/sbom).write_text(json.dumps(doc))
        row={'image_id':identity,'scan':scan,'sbom':sbom}
        for key in ['scan','sbom']:row[key+'_sha256']=hashlib.sha256((images/row[key]).read_bytes()).hexdigest()
        index.append(row);summary.append({'image_id':identity,'high':0,'critical':0,'total':0,'status':'PASS'})
    (images/'summary.json').write_text(json.dumps(summary));(images/'sbom-index.json').write_text(json.dumps(index))
    (images/'build-provenance.json').write_text(json.dumps({'source_commit':git(root,'rev-parse','HEAD'),'source_tree':git(root,'rev-parse','HEAD^{tree}'),'subjects':subjects}))
    return root,evidence,tmp_path


def test_reproducible_package_and_exact_history_restore(fixture):
    root,evidence,folder=fixture
    a=pkg.assemble(root,evidence,folder/'a');pkg.assemble(root,evidence,folder/'b')
    assert a['migration_head']=='0049_pushover_notifications'
    archive=folder/'a'/a['archive']
    assert archive.read_bytes()==(folder/'b'/archive.name).read_bytes()
    with tarfile.open(archive) as tar:
        prefix='nwo-noc-'+pkg.VERSION+'/'
        assert tar.extractfile(prefix+'install.sh').read()==(root/'scripts/release/package_install.sh').read_bytes()
        assert tar.extractfile(prefix+'bootstrap-ubuntu.sh').read()==(root/'scripts/release/bootstrap-ubuntu.sh').read_bytes()
        assert b'sudo bash install.sh' in tar.extractfile(prefix+'START-HERE.md').read()
        for line in tar.extractfile(prefix+'CONTENTS.sha256').read().decode().splitlines():
            digest,name=line.split('  ');assert hashlib.sha256(tar.extractfile(prefix+name).read()).hexdigest()==digest
        bundle=folder/'source.bundle';bundle.write_bytes(tar.extractfile(prefix+'source.bundle').read())
        assert b'NOASSERTION' in tar.extractfile(prefix+'evidence/source-locks.spdx.json').read()
    clone=folder/'clone';subprocess.run(['git','clone','-q','--no-checkout',str(bundle),str(clone)],check=True,capture_output=True)
    git(clone,'checkout','--detach',a['commit'])
    assert git(clone,'rev-parse','HEAD^{tree}')==a['tree'] and not git(clone,'status','--porcelain')
    assert not a['production_authorized'] and not a['images_included']
    performance=a['performance_qualification']
    assert performance['status']=='NOT QUALIFIED' and performance['outstanding']==['original','combined','six-hour']
    assert performance['shared_runner_diagnostics']=='NOT PROVIDED'


def test_real_package_launcher_is_syntax_valid_and_refuses_noninteractive_use(tmp_path):
    root=Path(__file__).resolve().parents[2]
    launcher=root/'scripts/release/package_install.sh'
    subprocess.run(['bash','-n',str(launcher)],check=True)
    result=subprocess.run(['bash',str(launcher)],stdin=subprocess.DEVNULL,capture_output=True,text=True)
    assert result.returncode==2 and 'interactive terminal' in result.stderr


@pytest.mark.parametrize('defect',['dirty','missing-spdx','altered-spdx','mismatched-source','high','symlink','missing-installer'])
def test_rejected_candidate_never_creates_output(fixture,defect):
    root,evidence,folder=fixture
    if defect=='dirty':(root/'unreviewed').write_text('fixture')
    elif defect=='missing-spdx':(evidence/'source-locks.spdx.json').unlink()
    elif defect=='altered-spdx':(evidence/'images/sbom-image-0.spdx.json').write_text('{}')
    elif defect=='mismatched-source':
        p=evidence/'images/build-provenance.json';d=json.loads(p.read_text());d['source_commit']='f'*40;p.write_text(json.dumps(d))
    elif defect=='high':
        p=evidence/'images/summary.json';d=json.loads(p.read_text());d[0]['high']=1;p.write_text(json.dumps(d))
    elif defect=='symlink':(evidence/'linked.json').symlink_to(evidence/'source-locks.spdx.json')
    else:(root/'install.sh').unlink()
    with pytest.raises(ValueError):pkg.assemble(root,evidence,folder/'rejected')
    assert not (folder/'rejected').exists()


def test_historical_failures_are_retained_and_output_is_not_overwritten(fixture):
    root,evidence,folder=fixture
    prior=evidence/'baseline-image-security-evidence';prior.mkdir()
    (prior/'summary.json').write_text(json.dumps([{'image_id':'historical','high':39,'critical':1,'status':'FAIL'}]))
    m=pkg.assemble(root,evidence,folder/'out')
    with tarfile.open(folder/'out'/m['archive']) as tar:
        name=next(n for n in tar.getnames() if 'baseline-image-security-evidence/summary.json' in n)
        assert json.loads(tar.extractfile(name).read())[0]['high']==39
    with pytest.raises(ValueError):pkg.assemble(root,evidence,folder/'out')


def test_forged_clean_summary_cannot_hide_raw_high_finding(fixture):
    root,evidence,folder=fixture
    scan=evidence/'images/image-0.json';body=json.loads(scan.read_text());body['Results']=[{'Vulnerabilities':[{'Severity':'HIGH','VulnerabilityID':'synthetic-negative-fixture'}]}];scan.write_text(json.dumps(body))
    index=evidence/'images/sbom-index.json';rows=json.loads(index.read_text());rows[0]['scan_sha256']=hashlib.sha256(scan.read_bytes()).hexdigest();index.write_text(json.dumps(rows))
    with pytest.raises(ValueError,match='Raw findings'):pkg.assemble(root,evidence,folder/'bad')


def test_missing_image_spdx_coverage_is_not_replaced_by_extra_inventory(fixture):
    root,evidence,folder=fixture
    index=evidence/'images/sbom-index.json';rows=json.loads(index.read_text());index.write_text(json.dumps(rows[:-1]))
    with pytest.raises(ValueError,match='coverage'):pkg.assemble(root,evidence,folder/'bad')


def test_shallow_bundle_is_rejected_before_output(fixture):
    root,evidence,folder=fixture
    (root/'second').write_text('fixture');git(root,'add','.')
    git(root,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','second')
    shallow=folder/'shallow'
    subprocess.run(['git','clone','-q','--depth','1',root.as_uri(),str(shallow)],check=True,capture_output=True)
    assert git(shallow,'rev-parse','--is-shallow-repository')=='true'
    with pytest.raises(ValueError,match='shallow'):pkg.assemble(shallow,evidence,folder/'bad')
    assert not (folder/'bad').exists()


def test_unrelated_repository_is_rejected(fixture,monkeypatch):
    root,evidence,folder=fixture;monkeypatch.setattr(pkg,'BASELINE','f'*40)
    with pytest.raises(ValueError,match='ancestry'):pkg.assemble(root,evidence,folder/'bad')


def test_bundle_retains_only_required_side_history_without_changing_candidate(tmp_path):
    root=tmp_path/'repo';root.mkdir();git(root,'init','-q')
    (root/'base').write_text('accepted');git(root,'add','.')
    git(root,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','base')
    git(root,'checkout','-qb','required-original')
    (root/'side-only').write_text('audit evidence, never installed')
    git(root,'add','.');git(root,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','side audit')
    original=git(root,'rev-parse','HEAD')
    git(root,'checkout','--detach','HEAD^')
    (root/'candidate').write_text('accepted candidate');git(root,'add','.')
    git(root,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','candidate')
    candidate=git(root,'rev-parse','HEAD');tree=git(root,'rev-parse','HEAD^{tree}')
    refs=git(root,'show-ref')
    bundle=tmp_path/'source.bundle';pkg.source_bundle(root,bundle,[original])
    assert git(root,'show-ref')==refs and git(root,'rev-parse','HEAD')==candidate
    clone=tmp_path/'clone';subprocess.run(['git','clone','-q','--no-checkout',str(bundle),str(clone)],check=True,capture_output=True)
    git(clone,'checkout','--detach',candidate)
    assert git(clone,'rev-parse','HEAD^{tree}')==tree and not (clone/'side-only').exists()
    assert git(clone,'cat-file','-t',original)=='commit'
    # Original is deliberately not a candidate ancestor, but is retained by a
    # named ref; normal repository GC cannot silently drop required audit proof.
    assert subprocess.run(['git','merge-base','--is-ancestor',original,candidate],cwd=clone).returncode==1
    assert original in git(clone,'show-ref') and not git(clone,'status','--porcelain')


@pytest.mark.parametrize('defect',['missing-parent','branched'])
def test_package_rejects_invalid_committed_migration_chain(fixture,defect):
    root,evidence,folder=fixture
    migrations=root/'backend/alembic/versions'
    if defect=='missing-parent':
        (migrations/'0043_customer_health.py').unlink()
    else:
        (migrations/'0044_unreviewed_branch.py').write_text("revision='0044_unreviewed_branch'\ndown_revision='0043_customer_health'\n")
    git(root,'add','-A');git(root,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','invalid migration fixture')
    # Exact-source scan identity must be current so the chain check is exercised.
    p=evidence/'images/build-provenance.json';value=json.loads(p.read_text());value.update(source_commit=git(root,'rev-parse','HEAD'),source_tree=git(root,'rev-parse','HEAD^{tree}'));p.write_text(json.dumps(value))
    with pytest.raises(ValueError,match='migration|Migration'):
        pkg.assemble(root,evidence,folder/'rejected')
    assert not (folder/'rejected').exists()
