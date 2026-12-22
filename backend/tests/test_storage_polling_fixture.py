"""Entrypoint protocol checks with fake measurement; never performance evidence."""
import importlib.util
import json
import os
from pathlib import Path
import signal
import pytest
from sqlalchemy.orm import Session


@pytest.fixture
def driver(monkeypatch):
    for key,value in {'SECRET_KEY':'storage-fixture-unit-only-secret-long000',
                      'DATABASE_URL':'sqlite+pysqlite:///:memory:',
                      'ADMIN_PASSWORD':'synthetic-unit-only'}.items():
        if not os.getenv(key):monkeypatch.setenv(key,value)
    path=Path(__file__).resolve().parents[2]/'scripts/release/storage_polling_fixture.py'
    monkeypatch.syspath_prepend(str(path.parent))
    spec=importlib.util.spec_from_file_location('storage_fixture_unit',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def test_monitoring_only_entrypoint_restores_hooks_and_never_logs_arguments(driver,monkeypatch,capsys):
    monkeypatch.setenv('NOC_STORAGE_DIAGNOSTIC_PROFILE','A')
    monkeypatch.delenv('NOC_STORAGE_COMBINED_CUSTOMERS',raising=False)
    original_sync=lambda *a,**k:None
    original_commit=lambda *a,**k:None
    monkeypatch.setattr(os,'fsync',original_sync);monkeypatch.setattr(Session,'commit',original_commit)
    original_signal=signal.getsignal(signal.SIGTERM)
    def fake(size,**kwargs):
        assert size==1000 and kwargs['mature_history']==1000
        kwargs['before_measurement']()
        os.fsync(123,private_fake_argument='must-not-log')
        Session.commit(None,private_fake_argument='must-not-log')
        return {'synthetic_unit_only':True}
    monkeypatch.setattr(driver,'measure',fake);driver.main()
    raw=capsys.readouterr().out;result=json.loads(raw)
    assert 'must-not-log' not in raw
    assert len(result['storage_transaction_events']['events'])==2
    assert os.fsync is original_sync and Session.commit is original_commit
    assert signal.getsignal(signal.SIGTERM)==original_signal


def test_full_combined_preserves_original_real_clock_entrypoint(driver,monkeypatch,capsys):
    from app import monitoring_isolation
    monkeypatch.setenv('NOC_STORAGE_DIAGNOSTIC_PROFILE','A');monkeypatch.setenv('NOC_STORAGE_COMBINED_CUSTOMERS','500')
    calls=[]
    class Companion:
        def __init__(self,customers):self.customers=customers
        def begin_round(self,n,at):calls.append(n)
    monkeypatch.setattr(monitoring_isolation,'IsolatedCompanion',Companion)
    def fake(size,**kwargs):
        assert size==1000 and kwargs['sustained'] is True and kwargs['mature_history']==1000
        assert 'before_measurement' not in kwargs
        c=kwargs['combined_observer'];assert c.customers==500;c.begin_round(1,None)
        return {'synthetic_unit_only':True}
    monkeypatch.setattr(driver,'measure',fake);driver.main()
    assert calls==[1]
    assert json.loads(capsys.readouterr().out)['synthetic_unit_only']


def test_partial_failure_retains_trace_and_restores_signal(driver,monkeypatch,capsys):
    monkeypatch.setenv('NOC_STORAGE_DIAGNOSTIC_PROFILE','A');monkeypatch.delenv('NOC_STORAGE_COMBINED_CUSTOMERS',raising=False)
    old=signal.getsignal(signal.SIGTERM)
    def fail(*args,**kwargs):kwargs['before_measurement']();raise ValueError('fixture failure')
    monkeypatch.setattr(driver,'measure',fail)
    with pytest.raises(ValueError):driver.main()
    result=json.loads(capsys.readouterr().out)
    assert result['storage_incomplete'] and result['failure_type']=='ValueError'
    assert signal.getsignal(signal.SIGTERM)==old


def test_phase_wrappers_preserve_measurement_contract_and_restore_hooks(driver,monkeypatch,capsys):
    from app import monitoring_benchmark as benchmark, monitoring_seed, monitoring_backfill
    from contextlib import nullcontext
    from types import SimpleNamespace
    monkeypatch.setenv('NOC_STORAGE_DIAGNOSTIC_PROFILE','A')
    monkeypatch.setenv('NOC_STORAGE_PROGRESS','1')
    monkeypatch.delenv('NOC_STORAGE_COMBINED_CUSTOMERS',raising=False)
    create_all=lambda *a,**k:None
    seed=lambda *a,**k:None
    batch=lambda *a,**k:{'rebuilt':0}
    reset=lambda *a,**k:None
    snapshot=lambda *a,**k:{'unchanged':True}
    health=lambda *a,**k:{'unchanged':True}
    engine=SimpleNamespace(begin=lambda:nullcontext(),dispose=lambda:None)
    create_engine=lambda *a,**k:engine
    for obj,name,fn in [(benchmark.Base.metadata,'create_all',create_all),
                        (monitoring_seed,'seed',seed),(monitoring_backfill,'batch',batch),
                        (benchmark.PollProfile,'reset',reset),(benchmark.RuntimeDiagnostics,'snapshot',snapshot),
                        (benchmark,'health',health),(benchmark,'create_engine',create_engine)]:
        monkeypatch.setattr(obj,name,fn)
    def fake(size,**kwargs):
        assert size==1000 and kwargs['mature_history']==1000
        benchmark.create_engine('synthetic')
        benchmark.Base.metadata.create_all(None)
        monitoring_seed.seed(None,1000,None)
        monitoring_backfill.batch(None)
        kwargs['before_measurement']()
        for n in range(6):
            benchmark.PollProfile.reset(None)
            assert benchmark.RuntimeDiagnostics.snapshot(None)=={'unchanged':True}
        assert benchmark.health(None)=={'unchanged':True}
        with engine.begin():pass
        engine.dispose()
        return {'synthetic_unit_only':True,'unchanged':True}
    monkeypatch.setattr(driver,'measure',fake);driver.main()
    rows=[json.loads(line) for line in capsys.readouterr().out.splitlines()]
    phases={r['phase'] for r in rows if r.get('runner_progress')}
    assert {'database_initialization','migrations_metadata','historical_seeding',
            'historical_projection_backfill','monitoring_round','integrity_verification',
            'final_integrity_verification','cleanup','evidence_serialization'}<=phases
    assert any(r.get('last_completed_round')==6 for r in rows)
    assert any(r.get('synthetic_unit_only') and r['unchanged'] for r in rows)
    assert benchmark.create_engine is create_engine and monitoring_seed.seed is seed
