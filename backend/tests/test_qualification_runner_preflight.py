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



def test_500_device_class_is_explicit_in_every_measured_command(tmp_path):
    p,d,at=fixture(tmp_path)
    for devices in (None,1000,500):
        if devices:d['devices']=devices
        p.write_text(json.dumps(d));assert inputs(p,phase='six-hour',at=at)==d
        for phase in ('original','combined','six-hour'):
            for command in plan(d,phase,tmp_path):
                assert ('--devices' in command)==(devices==500)
                if devices==500:assert command[command.index('--devices')+1]=='500'
    for bad in (250,True,'500',501):
        d['devices']=bad;p.write_text(json.dumps(d))
        with pytest.raises(ValueError):inputs(p,phase='six-hour',at=at)


def test_separate_diagnostics_have_no_500_device_variant(tmp_path):
    from pilot_benchmark import main,measure
    for mode in (['--diagnostic-stacks'],['--extended-diagnostic'],['--matched-layout','process']):
        with pytest.raises(SystemExit):main(['--backend','b','--postgres','p','--output',str(tmp_path/'x.json'),'--devices','500',*mode])
    for options in ({'devices':250},{'devices':500,'extended':True},{'devices':500,'combined':True}):
        with pytest.raises(ValueError):measure('b','p',tmp_path/'x.json',**options)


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


def test_prepare_writes_private_exclusive_inputs_with_real_files(tmp_path,monkeypatch):
    import qualification_runner as runner
    from types import SimpleNamespace
    scans=tmp_path/'scans';scans.mkdir()
    ids=['sha256:'+'a'*64,'sha256:'+'b'*64]
    for n,ident in enumerate(ids):
        (scans/f'image-{n}.json').write_text(json.dumps({'Metadata':{'ImageID':ident}}))
    def output(command,**kwargs):
        if command[:2]==['docker','image']:return command[-1]+'\n'
        if command[1]=='status':return ''
        return ('c' if command[-1]=='HEAD' else 'd')*40+'\n'
    monkeypatch.setattr(runner.subprocess,'check_output',output)
    target=tmp_path/'reviewed-inputs.json'
    args=SimpleNamespace(security=scans,backend=ids[0],postgres=ids[1],
        authorization_reference='synthetic isolated test',lease_expires_at='2026-12-14T00:00:00Z',customers=500,devices=500,inputs=target)
    runner.prepare(args)
    assert target.stat().st_mode&0o777==0o600
    original=target.read_bytes();assert json.loads(original)['backend']['image_id']==ids[0]
    with pytest.raises(FileExistsError):runner.prepare(args)
    assert target.read_bytes()==original
    target.unlink();protected=tmp_path/'protected';protected.write_text('preserve existing evidence')
    target.symlink_to(protected)
    with pytest.raises(OSError):runner.prepare(args)
    assert protected.read_text()=='preserve existing evidence'


def test_execution_creates_private_command_log_and_preserves_failure(tmp_path,monkeypatch):
    import qualification_runner as runner
    from types import SimpleNamespace
    data={'backend':{'image_id':'sha256:'+'a'*64},'postgres':{'image_id':'sha256:'+'b'*64},
          'customer_profile':500,'source_commit':'c'*40,'source_tree':'d'*40,
          'lease_expires_at':(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat()}
    monkeypatch.setattr(runner,'inputs',lambda *a,**k:data)
    monkeypatch.setattr(runner,'preflight',lambda *a,**k:{'status':'PASS'})
    monkeypatch.setattr(runner,'plan',lambda *a,**k:[['synthetic-command']])
    def execute(command,**kwargs):
        kwargs['stdout'].write('synthetic failed diagnostic retained\n')
        return SimpleNamespace(returncode=1)
    monkeypatch.setattr(runner.subprocess,'run',execute)
    args=SimpleNamespace(inputs=tmp_path/'inputs.json',phase='matched',evidence=tmp_path,execute=True)
    assert runner.run(args)==1
    directory=next(tmp_path.glob('run-*'));log=directory/'command-0.log'
    assert log.stat().st_mode&0o777==0o600
    assert 'failed diagnostic retained' in log.read_text()
    assert json.loads((directory/'execution.json').read_text())['status']=='FAIL'
    assert 'command-0.log' in (directory/'SHA256SUMS').read_text()


@pytest.mark.parametrize('slowest,code',[(15.0,0),(15.001,1),(None,1)])
def test_original_phase_fails_on_a_slow_or_missing_mature_result(tmp_path,monkeypatch,slowest,code):
    import qualification_runner as runner
    from collect_qualification import PHASES
    from types import SimpleNamespace
    data={'backend':{'image_id':'sha256:'+'a'*64},'postgres':{'image_id':'sha256:'+'b'*64},
          'customer_profile':500,'source_commit':'c'*40,'source_tree':'d'*40,
          'lease_expires_at':(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat()}
    monkeypatch.setattr(runner,'inputs',lambda *a,**k:data)
    monkeypatch.setattr(runner,'preflight',lambda *a,**k:{'status':'PASS'})
    def execute(command,**kwargs):
        target=Path(command[command.index('--output')+1])
        if target.name=='mature.json' and slowest is not None:
            report=proof()['mature'];report['records'][-1]['rounds'][0]['elapsed_seconds']=slowest;target.write_text(json.dumps(report))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(runner.subprocess,'run',execute)
    assert runner.run(SimpleNamespace(inputs=tmp_path/'inputs.json',phase='original',evidence=tmp_path,execute=True))==code
    summary=json.loads(next(tmp_path.glob('run-*/execution.json')).read_text())
    assert len(summary['results'])==PHASES['original'] and summary['status']==('FAIL' if code else 'PASS')
