import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
import storage_assessment as assessment


def test_distribution_keeps_all_unfavorable_measurements():
    result=assessment.latency([1,2,3,1000])
    assert result['all_ms']==[1,2,3,1000]
    assert result['median_ms']==2.5
    assert result['p95_ms']==result['p99_ms']==result['max_ms']==1000


def test_read_only_default_and_missing_authorization_do_not_write(monkeypatch,tmp_path):
    monkeypatch.setattr(assessment,'inspect',lambda p:{'fixture':True})
    assert assessment.assess(tmp_path)['status']=='PLAN ONLY'
    assert list(tmp_path.iterdir())==[]
    with pytest.raises(ValueError,match='authorization'):
        assessment.assess(tmp_path,execute=True)
    assert list(tmp_path.iterdir())==[]


def test_blocked_preflight_never_creates_temporary_files(monkeypatch,tmp_path):
    def blocked(p):raise ValueError('Not ext4')
    monkeypatch.setattr(assessment,'inspect',blocked)
    result=assessment.assess(tmp_path,execute=True,authorization_reference='isolatedfixture')
    assert result['status']=='BLOCKED' and not result['executed']
    assert list(tmp_path.iterdir())==[]


def test_exact_bounded_operations_preserve_unrelated_files(monkeypatch,tmp_path):
    monkeypatch.setattr(assessment,'inspect',lambda p:{'fixture':True})
    calls=[];monkeypatch.setattr(assessment.os,'fsync',lambda fd:calls.append(fd))
    unrelated=tmp_path/'preserve';unrelated.write_text('existing')
    result=assessment.assess(tmp_path,execute=True,authorization_reference='isolatedfixture')
    assert not result['qualification'] and result['executed']
    assert len(calls)==64*3
    assert all(v['count']==64 for v in result['latency'].values())
    assert list(tmp_path.iterdir())==[unrelated]


def test_failed_storage_retains_partial_measurements(monkeypatch,tmp_path):
    monkeypatch.setattr(assessment,'inspect',lambda p:{'fixture':True})
    calls=[]
    def sync(fd):
        calls.append(fd)
        if len(calls)==5:raise OSError('injected fixture failure')
    monkeypatch.setattr(assessment.os,'fsync',sync)
    result=assessment.assess(tmp_path,execute=True,authorization_reference='isolatedfixture')
    assert result['failure_type']=='OSError'
    assert result['latency']['file_fsync']['count']==2
    assert result['latency']['remove_directory_fsync']['count']==1
    assert not result['qualification'] and list(tmp_path.iterdir())==[]


def test_symlink_or_public_directory_rejected_before_docker(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError,match='0700'):assessment.inspect(tmp_path)
    link=tmp_path/'link';link.symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ValueError):assessment.inspect(link)


@pytest.mark.parametrize('options',['rw,nobarrier,data=writeback','rw,barrier=0','rw,barriers=0',
                                   'ro,relatime','rw,noload','rw,norecovery',''])
def test_mount_flags_cannot_silently_weaken_qualification(options):
    from qualified_environment import require_storage_mount
    with pytest.raises(ValueError):require_storage_mount('ext4',options)


def test_default_barriers_are_supported_without_claiming_physical_guarantees():
    from qualified_environment import require_storage_mount
    result=require_storage_mount('ext4','rw,relatime,data=ordered')
    assert result['write_barriers_not_explicitly_disabled']
    assert 'operator' in result['physical_flush_guarantees']
    with pytest.raises(ValueError):require_storage_mount('overlay','rw')
