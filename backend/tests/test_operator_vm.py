"""Manual VM packaging contracts; no external VM or qualification claims."""
from datetime import datetime,timedelta,timezone
import json
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile
import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/release'))
import operator_vm as op
import build_operator as builder
import package_qualification_runner as package


@pytest.fixture(autouse=True)
def globals_restored(monkeypatch):
    for key in ('SOURCE','TREE','KIT_ZIP','KIT_TAR','BACKEND','POSTGRES','ROOT_NAME','RUNS'):
        monkeypatch.setattr(op,key,getattr(op,key))


def review(source=None,tree=None):
    return {'source_commit':source or op.SOURCE,'source_tree':tree or op.TREE,'review_complete':True,
            'production_authorized':False,'single_baseline_diagnostic_authorized':True,
            'native_smoke_passed_both_runs':True,'image_security_passed_both_runs':True,
            'jobs':[{'run_id':r,'name':n,'status':'completed','conclusion':'success'} for r in (1,2) for n in op.JOBS]}


@pytest.fixture
def configured(tmp_path):
    config={'source':'a'*40,'tree':'b'*40,'kit_zip':'c'*64,'kit_tar':'d'*64,
            'backend':op.BACKEND,'postgres':op.POSTGRES,'runs':[1,2]}
    p=tmp_path/'helper.pyz'
    with zipfile.ZipFile(p,'w') as z:z.writestr('BUNDLE.json',json.dumps(config))
    op.configure(p)
    return p


@pytest.mark.parametrize('case',['pending','missing','duplicate','failed','source','tree','smoke','security','approval','production'])
def test_review_fails_closed(configured,case):
    data=review()
    if case=='pending':data['jobs'][0]['status']='in_progress'
    if case=='missing':data['jobs'].pop()
    if case=='duplicate':data['jobs'][0]=data['jobs'][1]
    if case=='failed':data['jobs'][0]['conclusion']='failure'
    if case=='source':data['source_commit']='0'*40
    if case=='tree':data['source_tree']='0'*40
    if case=='smoke':data['native_smoke_passed_both_runs']=False
    if case=='security':data['image_security_passed_both_runs']=False
    if case=='approval':data['single_baseline_diagnostic_authorized']=False
    if case=='production':data['production_authorized']=True
    with pytest.raises(ValueError):op.review_ready(data)


def test_packaging_is_deterministic_and_requires_completed_review(tmp_path,monkeypatch):
    source=tmp_path/'source';(source/'scripts/release').mkdir(parents=True)
    (source/'scripts/release/operator_vm.py').write_bytes(Path(op.__file__).read_bytes())
    subprocess.run(['git','init',str(source)],check=True,capture_output=True)
    subprocess.run(['git','add','.'],cwd=source,check=True)
    subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-m','Synthetic source'],cwd=source,check=True,capture_output=True)
    sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()
    tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=source,text=True).strip()
    monkeypatch.setattr(package,'ROOT',source);monkeypatch.setattr(builder,'ROOT',source)
    tar=package.build(tmp_path/'kit');artifact=tmp_path/'artifact.zip'
    with zipfile.ZipFile(artifact,'w') as z:z.write(tar,tar.name)
    data=review(sha,tree);rp=tmp_path/'review.json';rp.write_text(json.dumps(data))
    a=tmp_path/'a.pyz';b=tmp_path/'b.pyz'
    assert builder.build(artifact,rp,a,op.BACKEND,op.POSTGRES)==builder.build(artifact,rp,b,op.BACKEND,op.POSTGRES)
    assert a.read_bytes()==b.read_bytes()
    with zipfile.ZipFile(a) as z:
        op.configure(a);op.review_ready(json.loads(z.read('CI-REVIEW.json')))
        entries=op.verify_kit(z.read('runner-artifact.zip'))
        assert entries['scripts/release/operator_vm.py']==Path(op.__file__).read_bytes()
    data['jobs'][0]['status']='in_progress';rp.write_text(json.dumps(data))
    with pytest.raises(ValueError):builder.build(artifact,rp,tmp_path/'blocked.pyz',op.BACKEND,op.POSTGRES)
    assert not (tmp_path/'blocked.pyz').exists()


def security_fixture(tmp_path,at):
    source=tmp_path/'security';source.mkdir();index=[];summary=[]
    for n,identity in enumerate((op.BACKEND,op.POSTGRES)):
        raw=json.dumps({'Metadata':{'ImageID':identity},'CreatedAt':at.isoformat(),'Results':[{'Vulnerabilities':[]}]}).encode()
        spdx=json.dumps({'spdxVersion':'SPDX-2.3','packages':[{'name':'synthetic'}]}).encode()
        row={'image_id':identity,'scan':f'image-{n}.json','scan_sha256':hashlib.sha256(raw).hexdigest(),'sbom':f'sbom-image-{n}.spdx.json','sbom_sha256':hashlib.sha256(spdx).hexdigest()}
        (source/row['scan']).write_bytes(raw);(source/row['sbom']).write_bytes(spdx);index.append(row);summary.append({'image_id':identity})
    (source/'sbom-index.json').write_text(json.dumps(index));(source/'summary.json').write_text(json.dumps(summary))
    return source


def test_current_security_reused_without_rescan_or_mutation(tmp_path):
    now=datetime.now(timezone.utc);source=security_fixture(tmp_path,now);before={p.name:p.read_bytes() for p in source.iterdir()}
    target=tmp_path/'reused'
    assert op.reuse_security(source,target,(op.BACKEND,op.POSTGRES),at=now)
    assert {p.name:p.read_bytes() for p in source.iterdir()}==before
    assert all(p.stat().st_mode&0o777==0o600 for p in target.iterdir())


def test_stale_security_requires_fresh_scan_without_copy(tmp_path):
    now=datetime.now(timezone.utc);source=security_fixture(tmp_path,now-timedelta(hours=25));target=tmp_path/'target'
    assert not op.reuse_security(source,target,(op.BACKEND,op.POSTGRES),at=now)
    assert not target.exists()


def test_modified_scan_checksum_cannot_be_reused(tmp_path):
    now=datetime.now(timezone.utc);source=security_fixture(tmp_path,now)
    (source/'image-0.json').write_text('{}')
    with pytest.raises(ValueError):op.reuse_security(source,tmp_path/'target',(op.BACKEND,op.POSTGRES),at=now)
    assert not (tmp_path/'target').exists()


def test_unknown_rounds_are_not_replaced_with_estimates(tmp_path):
    p=tmp_path/'baseline.json';p.write_text('{"partial":')
    result=op.summarize(p,completed=False)
    assert result['retained_rounds']==0 and result['rounds_exceeding15'] is None
    assert result['observed_seed_wrapper_seconds'] is None
    assert not result['software_qualified']


def test_duplicate_baseline_attempt_is_preserved(configured,tmp_path):
    root=tmp_path/'attempt';root.mkdir();evidence=root/'evidence';evidence.mkdir()
    bundle=configured;inputs=root/'inputs.json';inputs.write_text('{}');smoke=evidence/'smoke.json';smoke.write_text('{}')
    state={'source':op.SOURCE,'tree':op.TREE,'backend':op.BACKEND,'postgres':op.POSTGRES,'status':'READY FOR ONE BASELINE','production_authorized':False,
           'bundle_sha256':op.digest(bundle),'inputs_sha256':op.digest(inputs),'smoke_sha256':op.digest(smoke)}
    (root/'BASELINE-STARTED.json').write_text('retained')
    with pytest.raises(ValueError,match='already attempted'):op.Operator(root,bundle)._baseline(state)
    assert (root/'BASELINE-STARTED.json').read_text()=='retained'


def test_existing_interrupted_rounds_captured_without_modification(tmp_path):
    root=tmp_path/'old';root.mkdir();file=root/'baseline-A.rounds.jsonl'
    raw=json.dumps({'round':1,'elapsed_seconds':11.25,'samples':1000})+'\n';file.write_text(raw)
    (root/'inputs.json').write_text('private input must not be read')
    result=op.capture_previous([root])
    assert len(result['attempts'])==1
    assert result['attempts'][0]['summary']['rounds'][0]['seconds']==11.25
    assert file.read_text()==raw and not result['originals_modified']
