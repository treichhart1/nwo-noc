"""External runner orchestration tests; synthetic processes, not timing qualification."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
import runner_runtime as runtime


def test_private_checkout_staged_without_chmod_or_content_changes(tmp_path):
    source=tmp_path/'storage_polling_fixture.py';source.write_text('print(1)\n');source.chmod(0o600)
    old=os.umask(0o077)
    try:
        with runtime.readable_fixture(source) as files:
            staged=Path(files[source.name]['path']);parent=staged.parent
            assert staged.stat().st_mode & 0o777==0o444
            assert parent.stat().st_mode & 0o777==0o700
            assert staged.read_bytes()==source.read_bytes()
            assert files[source.name]['sha256']==hashlib.sha256(source.read_bytes()).hexdigest()
            assert source.stat().st_mode & 0o777==0o600
        assert not parent.exists()
    finally:os.umask(old)


def test_readability_uses_default_uid_and_checks_exact_hashes(tmp_path):
    source=tmp_path/'storage_polling_fixture.py';source.write_text('pass\n')
    with runtime.readable_fixture(source) as files:
        def run(args,**kwargs):
            assert '--user' not in args and '--network' in args and 'none' in args
            assert kwargs['timeout']==30
            # Execute only generated read/compile code with fixture paths substituted.
            code=args[-1].replace("Path('/diagnostic',n)",f"Path({str(Path(files[source.name]['path']).parent)!r},n)")
            result=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,check=True)
            return result
        assert runtime.check_readable('synthetic-image',files,run)['fixture_readability']=='PASS'


def test_progress_does_not_claim_unfinished_round_complete(capsys):
    p=runtime.Progress(interval=0.005);p.start()
    p.enter('monitoring_round',round_number=1)
    p.complete('monitoring_round');p.enter('integrity_verification')
    time.sleep(.02);p.close()
    rows=[json.loads(l) for l in capsys.readouterr().out.splitlines()]
    assert any(r['event']=='heartbeat' for r in rows)
    assert rows[-1]['last_completed_round']==0
    p.complete('integrity_verification',round_number=1)
    assert json.loads(capsys.readouterr().out)['last_completed_round']==1


def fake_run(args,**kwargs):
    if args[:2]==['docker','inspect']:
        return subprocess.CompletedProcess(args,0,json.dumps({'Status':'exited','OOMKilled':False,'ExitCode':137,'Error':'private-error'}),'')
    return subprocess.CompletedProcess(args,0,'{}','')


def test_phase_budget_retains_preparation_and_original_execution_limits(tmp_path,monkeypatch):
    now=[100.0];monkeypatch.setattr(runtime.time,'monotonic',lambda:now[0])
    path=tmp_path/'progress';path.write_text('')
    budget=runtime.PhaseBudget(100,1800,1800)
    now[0]=1788
    assert budget.remaining()==112
    event={'runner_progress':True,'event':'phase_start','phase':'monitoring_round','round':1,'monotonic_ns':1788000000000}
    path.write_text(json.dumps(event)+'\n');budget.observe(path)
    assert budget.remaining()==1800
    now[0]=1900
    with path.open('a') as stream:stream.write(json.dumps(dict(event,round=4,monotonic_ns=1900000000000))+'\n')
    budget.observe(path)
    assert budget.remaining()==1688 # Repeated phase events cannot extend the deadline.
    assert budget.timeout==1800 and budget.preparation_timeout==1800


def test_phase_budget_late_marker_cannot_revive_expired_preparation(tmp_path,monkeypatch):
    monkeypatch.setattr(runtime.time,'monotonic',lambda:2000.)
    path=tmp_path/'progress';path.write_text(json.dumps({'runner_progress':True,'event':'phase_start','phase':'monitoring_round','round':1,'monotonic_ns':1999000000000})+'\n')
    budget=runtime.PhaseBudget(100,1800,1800);budget.observe(path)
    assert budget.monitoring_started is None and budget.remaining()<0


def test_phase_budget_waits_for_complete_line_and_skips_large_record(tmp_path,monkeypatch):
    monkeypatch.setattr(runtime.time,'monotonic',lambda:150.)
    event=json.dumps({'runner_progress':True,'event':'phase_start','phase':'monitoring_round','round':1,'monotonic_ns':140000000000})
    path=tmp_path/'progress';path.write_text('x'*300000+'\n'+event[:20])
    budget=runtime.PhaseBudget(100,1800,1800);budget.observe(path)
    assert budget.monitoring_started is None
    with path.open('a') as stream:stream.write(event[20:]+'\n')
    budget.observe(path);assert budget.monitoring_started==140


def test_progress_tail_ignores_nonobject_json(tmp_path):
    path=tmp_path/'log';path.write_text('{"runner_progress":true,"round":1}\n[]\nnull\n7\n')
    assert runtime.last_progress(path)['round']==1


def test_attach_parser_failure_still_stops_and_retains_diagnostics(tmp_path,monkeypatch):
    real=subprocess.Popen
    monkeypatch.setattr(runtime.subprocess,'Popen',lambda args,**kwargs:real([sys.executable,'-c','import time;time.sleep(10)'],**kwargs))
    monkeypatch.setattr(runtime.PhaseBudget,'observe',lambda *a:(_ for _ in ()).throw(ValueError('bad phase')))
    stopped=[]
    def run(args,**kwargs):
        if args[:2]==['docker','stop']:stopped.append(args[-1])
        return fake_run(args,**kwargs)
    out=tmp_path/'trial.json'
    with pytest.raises(ValueError):runtime.attach('owned',out,timeout=1,preparation_timeout=1,run=run)
    summary=json.loads(out.with_suffix('.attach.json').read_text())
    assert summary['interruption_type']=='ValueError' and stopped==['owned']
    assert not summary['qualification_passed']


def test_attach_timeout_retains_phase_and_private_evidence(tmp_path,monkeypatch):
    real=subprocess.Popen
    code="import json,time;print(json.dumps({'runner_progress':True,'phase':'historical_seeding','round':0,'last_completed_round':0}),flush=True);print('private-stderr',file=__import__('sys').stderr,flush=True);time.sleep(10)"
    monkeypatch.setattr(runtime.subprocess,'Popen',lambda args,**kwargs:real([sys.executable,'-c',code],**kwargs))
    out=tmp_path/'trial.json'
    with pytest.raises(TimeoutError,match='timed out'):
        runtime.attach('owned-test',out,timeout=.15,heartbeat=.03,run=fake_run)
    report=json.loads(out.with_suffix('.attach.json').read_text())
    assert report['timed_out'] and report['last_progress']['phase']=='historical_seeding'
    assert not report['qualification_passed'] and 'Error' not in report['diagnostics']['state']
    for name in ('.attach.stdout.log','.attach.stderr.log','.attach.json'):
        assert out.with_suffix(name).stat().st_mode & 0o777==0o600
    assert 'private-stderr' in out.with_suffix('.attach.stderr.log').read_text()


def test_attach_success_retains_complete_stdout_and_redacts_fixture_password(tmp_path,monkeypatch):
    real=subprocess.Popen
    monkeypatch.setattr(runtime.subprocess,'Popen',lambda args,**kwargs:real([sys.executable,'-c',"print('complete-record');print('synthetic-ci-only',file=__import__('sys').stderr)"],**kwargs))
    result=runtime.attach('owned-test',tmp_path/'trial.json',timeout=2,run=fake_run)
    assert result.returncode==0 and result.stdout=='complete-record\n'
    assert result.stderr=='[REDACTED]\n'


def test_smoke_failure_cleans_only_owned_resources_and_retains_error(tmp_path,monkeypatch):
    import storage_smoke
    monkeypatch.setattr(storage_smoke,'check_readable',lambda *a: {'status':'PASS'})
    calls=[]
    def run(args,**kwargs):
        calls.append(args)
        if args[:3]==['docker','volume','inspect']:return subprocess.CompletedProcess(args,1,'','')
        if args[:2]==['docker','run']:raise RuntimeError('fixture initialization failure')
        return subprocess.CompletedProcess(args,0,'','')
    output=tmp_path/'smoke.json'
    with pytest.raises(RuntimeError):storage_smoke.smoke('sha256:'+'a'*64,'sha256:'+'b'*64,output,run)
    report=json.loads(output.read_text());assert report['status']=='FAIL'
    removed=[args[-1] for args in calls if args[:3] in (['docker','rm','-f'],['docker','volume','rm'])]
    assert removed and all(n.startswith('noc-storage-smoke-') for n in removed)
    assert not any('prune' in args for args in calls)


def test_failed_fixture_preflight_precedes_all_expensive_initialization(tmp_path,monkeypatch):
    import pilot_benchmark as benchmark
    import qualified_environment
    monkeypatch.setattr(qualified_environment,'read_host',lambda:{'cpus':8,'cgroup_version':'2','cgroup_driver':'systemd'})
    monkeypatch.setattr(benchmark,'verified_longrun_source',lambda *a,**k:{'source_commit':'synthetic'})
    calls=[]
    def run(args,**kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args,0,'sha256:'+'a'*64+'\n','')
    monkeypatch.setattr(benchmark,'command',run)
    staged=[]
    def fail(backend,files,run):
        staged.extend(Path(r['path']).parent for r in files.values())
        raise PermissionError('synthetic unreadable mount')
    monkeypatch.setattr(runtime,'check_readable',fail)
    output=tmp_path/'report.json'
    with pytest.raises(PermissionError):benchmark.measure('fixture','fixture',output,storage_profile='A')
    assert not any(args[:3] in (['docker','volume','create'],['docker','network','create']) for args in calls)
    assert staged and all(not p.exists() for p in staged)
    report=json.loads(output.read_text())
    assert report['target_status']=='NOT TESTED' and report['records']==[]


@pytest.mark.parametrize('temporary_server',[False,True])
def test_smoke_ownership_preparation_works_with_only_chown_capability(tmp_path,monkeypatch,temporary_server):
    import storage_smoke
    from types import SimpleNamespace
    monkeypatch.setattr(storage_smoke,'check_readable',lambda *a:{'fixture_readability':'PASS'})
    owner={'uid':0};readiness={'attempts':0}
    monkeypatch.setattr(storage_smoke.time,'sleep',lambda _:None)
    def chmod(path,mode):
        if owner['uid']!=0:raise PermissionError('CAP_FOWNER deliberately unavailable')
        assert mode==0o700
    def chown(path,uid,gid):owner['uid']=uid
    minimal_os=SimpleNamespace(chmod=chmod,chown=chown)
    def run(args,**kwargs):
        raw=''
        if args[:3]==['docker','volume','inspect']:return subprocess.CompletedProcess(args,1,'','')
        if '--entrypoint' in args and args[args.index('--entrypoint')+1]=='id':raw='70\n'
        if args[-1].startswith("import os; os.chmod('/probe'"):
            exec(compile(args[-1],'<owned-volume-preparation>','exec'),
                 {'__builtins__':{'__import__':lambda name,*a,**k:minimal_os}})
        if 'pg_isready' in args:
            assert args[args.index('-h')+1]=='127.0.0.1'
            readiness['attempts']+=1
            if temporary_server and readiness['attempts']==1:return subprocess.CompletedProcess(args,1,'temporary server is UNIX socket only','')
        if 'psql' in args:assert readiness['attempts']>=(2 if temporary_server else 1)
        if 'psql' in args and 'current_setting' in args[-1]:raw='on|on|on\n'
        if args[-1]=='/sys/fs/cgroup/memory.max':raw='1073741824\n'
        if args[-1]=='/sys/fs/cgroup/cpu.max':raw='200000 100000\n'
        return subprocess.CompletedProcess(args,0,raw,'')
    report=storage_smoke.smoke('sha256:'+'a'*64,'sha256:'+'b'*64,tmp_path/'smoke.json',run)
    assert owner['uid']==10001 and report['status']=='PASS' and not report['cleanup_errors']


@pytest.mark.parametrize('existing',['report','journal','symlink'])
def test_existing_attempt_evidence_refused_before_docker(tmp_path,monkeypatch,existing):
    import pilot_benchmark as benchmark
    output=tmp_path/'trial.json'
    protected=output if existing=='report' else output.with_suffix('.rounds.jsonl')
    if existing=='symlink':output.symlink_to(tmp_path/'missing-target')
    else:protected.write_text('original failed attempt')
    monkeypatch.setattr(benchmark,'command',lambda *a,**k:pytest.fail('No Docker operation allowed'))
    with pytest.raises(ValueError,match='existing attempts retained'):
        benchmark.measure('synthetic','synthetic',output)
    if existing!='symlink':assert protected.read_text()=='original failed attempt'
    else:assert output.is_symlink() and not (tmp_path/'missing-target').exists()


def test_smoke_command_failure_retains_private_stderr_and_active_phase(tmp_path,monkeypatch):
    import storage_smoke
    monkeypatch.setattr(storage_smoke,'check_readable',lambda *a:{'fixture_readability':'PASS'})
    def run(args,**kwargs):
        if args[:3]==['docker','volume','inspect']:return subprocess.CompletedProcess(args,1,'','')
        if '--entrypoint' in args:return subprocess.CompletedProcess(args,1,'','synthetic-ci-only initialization failure')
        return subprocess.CompletedProcess(args,0,'','')
    output=tmp_path/'smoke.json'
    with pytest.raises(RuntimeError,match='protected stderr'):
        storage_smoke.smoke('sha256:'+'a'*64,'sha256:'+'b'*64,output,run)
    report=json.loads(output.read_text())
    assert report['status']=='FAIL' and report['failure_phase']=='database_initialization'
    stderr=tmp_path/report['stderr_file']
    assert stderr.stat().st_mode & 0o777==0o600
    assert stderr.read_text()=='[REDACTED] initialization failure'
