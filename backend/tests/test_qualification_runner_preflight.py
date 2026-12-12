"""Fail-closed runner approvals and probes; synthetic unit data only."""
from datetime import datetime,timedelta,timezone
import hashlib,json,os,subprocess,sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
from qualification_preflight import inputs,runtime_probes
from qualification_runner import plan
from pilot_benchmark import require_isolation,require_six_hour
from test_monitoring_qualification import proof


def fixture(tmp_path):
    at=datetime(2026,12,12,tzinfo=timezone.utc);data={'source_commit':'a'*40,'source_tree':'b'*40,'purpose':'offline-qualification-only','authorization_reference':'SYNTHETIC TEST ONLY','lease_expires_at':(at+timedelta(hours=24)).isoformat(),'customer_profile':500}
    for n,role in enumerate(['backend','postgres']):
        ident='sha256:'+str(n)*64;path=tmp_path/(role+'.json');path.write_text(json.dumps({'CreatedAt':at.isoformat(),'Metadata':{'ImageID':ident},'Results':[{'Vulnerabilities':[]}]}));data[role]={'image_id':ident,'scan':str(path),'scan_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    path=tmp_path/'inputs.json';path.write_text(json.dumps(data));path.chmod(0o600);return path,data,at


def test_reviewed_inputs_and_plan_make_no_host_changes(tmp_path):
    p,d,at=fixture(tmp_path);assert inputs(p,phase='six-hour',at=at)==d
    commands=plan(d,'combined',tmp_path);assert len(commands)==6 and all('--combined-diagnostic' in c for c in commands)
    command=plan(d,'six-hour',tmp_path)[0];assert '--longrun-customers' in command and command[-1]=='500'


@pytest.mark.parametrize('bad',['short_lease','naive_lease','purpose','approval','mutable_image','scan_hash','scan_identity','high','stale','public_file','capacity'])
def test_unsafe_runner_inputs_rejected(tmp_path,bad):
    p,d,at=fixture(tmp_path)
    if bad=='short_lease':d['lease_expires_at']=(at+timedelta(hours=7)).isoformat()
    elif bad=='naive_lease':d['lease_expires_at']='2026-12-13T00:00:00'
    elif bad=='purpose':d['purpose']='production'
    elif bad=='approval':d['authorization_reference']=''
    elif bad=='mutable_image':d['backend']['image_id']='backend:latest'
    elif bad=='scan_hash':d['backend']['scan_sha256']='0'*64
    elif bad=='capacity':d['customer_profile']=True
    elif bad in ['scan_identity','high','stale']:
        scan=Path(d['backend']['scan']);s=json.loads(scan.read_text())
        if bad=='scan_identity':s['Metadata']['ImageID']='sha256:'+'f'*64
        if bad=='high':s['Results'][0]['Vulnerabilities']=[{'Severity':'HIGH'}]
        if bad=='stale':s['CreatedAt']=(at-timedelta(days=2)).isoformat()
        scan.write_text(json.dumps(s));d['backend']['scan_sha256']=hashlib.sha256(scan.read_bytes()).hexdigest()
    elif bad=='public_file':p.chmod(0o644)
    p.write_text(json.dumps(d))
    with pytest.raises(ValueError):inputs(p,phase='six-hour',at=at)


def test_enforcement_probes_verify_kernel_events_and_cleanup_only_owned_names():
    calls=[]
    def run(args,**kwargs):
        calls.append(args)
        if args[:3]==['docker','start','--attach']:
            if sum(c[:3]==['docker','start','--attach'] for c in calls)==1:return json.dumps({'quota':'50000 100000','stat':'nr_throttled 10\n'})
            raise subprocess.CalledProcessError(137,args)
        if args[:2]==['docker','inspect']:return json.dumps({'OOMKilled':True,'ExitCode':137})
        return ''
    result=runtime_probes('sha256:'+'a'*64,run);assert result['memory_limit_oom_verified']
    removes=[a for a in calls if a[:3]==['docker','rm','-f']];assert len(removes)==2 and all(a[-1].startswith('noc140c-probe-') for a in removes)
    assert not any('prune' in a for a in calls)
    assert all(a[a.index('--memory-swap')+1]=='64m' for a in calls if a[:2]==['docker','create'])


@pytest.mark.parametrize('field',['parent_resources','final_resources','resources'])
def test_split_or_missing_worker_resource_proof_rejected(field):
    c=proof()['long_duration']['records'][0]['combined_workload'];c[field]={'cpu_max':'400000 100000','memory_max':'805306368','cgroup_inode':42}
    with pytest.raises(ValueError):require_isolation(c)


def test_monitor_only_or_partial_six_hours_cannot_qualify():
    p=proof()['long_duration'];assert require_six_hour(p)
    p['records'][0].pop('combined_workload')
    with pytest.raises(ValueError):require_six_hour(p)


def test_blocked_execution_reports_remediation_without_creating_paths(tmp_path,monkeypatch,capsys):
    import qualification_runner as runner
    from types import SimpleNamespace
    target=tmp_path/'absent'/'evidence'
    monkeypatch.setattr(runner,'inputs',lambda *a,**k:{'backend':{'image_id':'sha256:'+'a'*64},'postgres':{'image_id':'sha256:'+'b'*64},'customer_profile':500})
    report={'status':'BLOCKED','checks':[{'check':'persistent_storage','remediation':'Private writable persistentext4 evidence directory required'}]}
    monkeypatch.setattr(runner,'preflight',lambda *a,**k:report)
    args=SimpleNamespace(inputs=tmp_path/'inputs.json',phase='six-hour',evidence=target,execute=True)
    assert runner.run(args)==2
    assert json.loads(capsys.readouterr().out)==report
    assert not target.exists()
