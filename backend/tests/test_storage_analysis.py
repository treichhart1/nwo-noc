import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
from storage_analysis import stamp,distribution,block_intervals,summarize_trial,cpu_seconds,io_intervals


def test_event_distribution_never_discards_slow_tail():
    d=distribution([{'duration_ns':n*1000000} for n in [1,2,3,900]])
    assert d==dict(count=4,min_ms=1,median_ms=2.5,p95_ms=900,p99_ms=900,max_ms=900)
    assert distribution([]) is None


def test_block_counters_are_per_device_with_real_units_and_gauges():
    a={'8:0':dict(name='disk',io_ms=20,weighted_io_ms=30,sectors_written=10,in_flight=4)}
    b={'8:0':dict(name='disk',io_ms=120,weighted_io_ms=230,sectors_written=20,in_flight=0)}
    assert block_intervals(a,b,1)['8:0']==dict(device_name='disk',in_flight_at_end=0,
        write_bytes=5120,busy_fraction_estimate=.1,average_queue_estimate=.2)
    b['8:0']['io_ms']=1
    assert block_intervals(a,b,1)['8:0']['busy_fraction_estimate'] is None
    assert block_intervals({},b,1)=={}


def test_naive_observation_time_is_rejected():
    with pytest.raises(ValueError,match='Timezone'):stamp('2026-12-13T00:00:00')
    assert stamp('2026-12-13T00:00:00Z').utcoffset().total_seconds()==0


def test_correlated_interval_reports_boundary_slack_and_missing_data():
    from test_pg_storage_diagnostics import observation
    from copy import deepcopy
    a=observation();a['observed_at']='2026-12-13T00:00:00Z'
    b=deepcopy(a);b['observed_at']='2026-12-13T00:00:02Z';b['wal']['wal_bytes']+=400
    event=dict(operation='transaction.commit',started_at='2026-12-13T00:00:01Z',duration_ns=1000000)
    row=dict(round=1,started_at='2026-12-13T00:00:00.5Z',completed_at='2026-12-13T00:00:01.5Z',elapsed_seconds=1,resources={'cpu_seconds':.5})
    report=dict(records=[dict(rounds=[row],storage_transaction_events={'events':[event]})],
        storage_observations={'samples':[dict(postgres=p,host={'diskstats':{}},postgres_container={}) for p in [a,b]]})
    result=summarize_trial(report)
    measured=result['rounds'][0]
    assert measured['observation_boundary']['pre_round_gap_seconds']==.5
    assert measured['observation_boundary']['post_round_gap_seconds']==.5
    assert measured['postgres_delta']['wal']['wal_bytes']==400
    assert result['whole_measured_window']['wal']['wal_bytes']==400
    assert measured['commit_latency']['count']==1
    assert measured['filesystem_fsync_latency'] is None
    report['storage_observations']['samples'].pop()
    assert summarize_trial(report)['rounds'][0]['postgres_delta'] is None


def test_container_cpu_io_resets_and_missing_counters_stay_unknown():
    assert cpu_seconds('usage_usec 100','usage_usec 1000100')==1
    assert cpu_seconds('usage_usec 100','usage_usec 1') is None
    assert cpu_seconds(None,None) is None
    assert io_intervals('8:0 wbytes=100','8:0 wbytes=300')['8:0']['wbytes']==200
    assert io_intervals('8:0 wbytes=100','8:0 wbytes=1')['8:0']['wbytes'] is None
