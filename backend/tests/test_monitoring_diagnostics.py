"""Diagnostics cannot change runtime policy or certify a profiled acceptance run."""
import gc
from types import SimpleNamespace
import pytest
from app.services.monitoring_diagnostics import RuntimeDiagnostics, cpu_evidence
from app.services.monitoring_profile import PollProfile


def test_gc_accounting_and_callback_cleanup(monkeypatch):
    d = RuntimeDiagnostics()
    prior = tuple(gc.callbacks)
    thresholds = gc.get_threshold()
    d.start()
    with monkeypatch.context() as m:
        ticks = iter([1000000, 3000000])
        m.setattr('app.services.monitoring_diagnostics.time.perf_counter_ns', lambda: next(ticks))
        d.gc_event('start', {'generation': 2})
        d.gc_event('stop', {'generation': 2, 'collected': 3, 'uncollectable': 0})
    d.close()
    assert tuple(gc.callbacks) == prior and gc.get_threshold() == thresholds
    assert d.collections[2] == [1, 2000000, 2000000, 3, 0]


def test_pool_balancing_and_orm_only_counts():
    d = RuntimeDiagnostics()
    a, b = object(), object()
    d.checkout(None, a, None); d.checkout(None, b, None)
    d.loaded(None, SimpleNamespace(secret='must never be emitted'))
    d.checkin(None, a); d.checkin(None, b)
    s = d.snapshot()
    assert s['pool'] == {'checkouts': 2, 'checkins': 2, 'checked_out': 0, 'peak_checked_out': 2}
    assert s['orm_objects_loaded'] == {'SimpleNamespace': 1}
    assert 'must never' not in str(s)


def test_unavailable_host_counters_are_not_zero(tmp_path):
    r = cpu_evidence(tmp_path, tmp_path)
    assert r['model'] is None and r['host_cpu_ticks'] is None and r['scaling_khz'] == []


@pytest.mark.parametrize('cpu', [False, True])
def test_profile_preserves_results_and_exceptions(cpu):
    p = PollProfile(stack_profile=cpu)
    assert p.wrap('scheduler.execute', lambda value: value + 1)(2) == 3
    def bad():
        raise ValueError('synthetic')
    with pytest.raises(ValueError, match='synthetic'):
        p.wrap('scheduler.execute', bad)()
    assert p.snapshot()['thread_cpu.scheduler.execute']['calls'] == 2
    assert p.stack_snapshot()['functions'] == []


def test_sampling_does_not_serialize_other_threads():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    p = PollProfile(stack_profile=True)
    p.start_sampler()
    barrier = Barrier(8)
    def collect(value):
        barrier.wait(timeout=5)
        return value
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(p.wrap('scheduler.execute', collect), range(8)))
    p.close_sampler()
    assert results == list(range(8))
    assert p.snapshot()['scheduler.execute']['calls'] == 8


def test_sampled_evidence_cannot_certify_acceptance():
    from test_monitoring_performance_gate import evidence,gate
    from test_release_hardening import evidence as sustained
    from pilot_benchmark import require_soak
    e=evidence()
    e['records'][0]['diagnostic_sampling_enabled']=True
    with pytest.raises(ValueError,match='Diagnostic'):gate.require_acceptance(e)
    e=sustained();e['records'][0]['diagnostic_sampling_enabled']=True
    with pytest.raises(ValueError,match='Diagnostic'):require_soak(e)


@pytest.mark.parametrize('filesystem',['overlay','xfs','tmpfs'])
def test_non_ext4_cannot_certify_acceptance(filesystem):
    from test_monitoring_performance_gate import evidence,gate
    e=evidence();e['volume_filesystems']['postgres']=filesystem
    with pytest.raises(ValueError,match='ext4'):gate.require_acceptance(e)


@pytest.mark.parametrize('flag',['--require-target','--soak','--diagnostic-stacks'])
def test_extended_diagnostic_cannot_replace_required_cli_gates(flag):
    from pilot_benchmark import main
    with pytest.raises(SystemExit):
        main(['--backend','synthetic','--postgres','synthetic','--output','/tmp/not-written.json','--extended-diagnostic',flag])


def test_extended_evidence_rejected_even_if_rounds_are_relabelled():
    from test_monitoring_performance_gate import evidence,gate
    from test_release_hardening import evidence as sustained
    from pilot_benchmark import require_soak
    for doc,validate in [(evidence(),gate.require_acceptance),(sustained(),require_soak)]:
        doc['extended_diagnostic']=True
        with pytest.raises(ValueError,match='Diagnostic'):validate(doc)


@pytest.mark.parametrize('diagnostic',['--mature-diagnostic','--six-hour-diagnostic'])
@pytest.mark.parametrize('gate',['--require-target','--soak','--diagnostic-stacks','--extended-diagnostic'])
def test_additional_diagnostics_are_separate_from_acceptance(diagnostic,gate):
    from pilot_benchmark import main
    with pytest.raises(SystemExit):
        main(['--backend','synthetic','--postgres','synthetic','--output','/tmp/not-written.json',diagnostic,gate])


def test_mature_evidence_cannot_be_relabelled_as_acceptance():
    from test_monitoring_performance_gate import evidence,gate
    from test_release_hardening import evidence as sustained
    from pilot_benchmark import require_soak
    for doc,validate in [(evidence(),gate.require_acceptance),(sustained(),require_soak)]:
        doc['records'][0]['mature_diagnostic']=True
        with pytest.raises(ValueError,match='Diagnostic'):validate(doc)
