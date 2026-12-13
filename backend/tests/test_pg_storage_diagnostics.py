"""Counter meaning and privacy boundaries, including unavailable measurements."""
import sys
from pathlib import Path
from copy import deepcopy
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts/release'))
from pg_storage import normalize, difference, diskstats, database_snapshot, SQL


def observation():
    return {'version':160014,'observed_at':'2026-12-13T00:00:00Z',
        'settings':dict(fsync='on', synchronous_commit='on',full_page_writes='on',
                        track_io_timing='off',track_wal_io_timing='off'),
        'wal':{'wal_bytes':100,'wal_write':10,'wal_sync':10,'wal_write_time':0,
               'wal_sync_time':0,'stats_reset':'same'},
        'bgwriter':{'checkpoints_timed':2,'stats_reset':'same'},
        'io':[{'backend_type':'client backend','object':'relation','context':'normal',
               'op_bytes':8192,'writes':10,'write_time':0,'fsyncs':2,'fsync_time':0,
               'stats_reset':'same'}],
        'databases':[{'datid':1,'xact_commit':20,'blk_read_time':0,'blk_write_time':0,
                      'stats_reset':'same'}]}


def test_disabled_timing_is_unknown_and_input_is_unchanged():
    raw=observation();value=normalize(raw)
    assert value['wal']['wal_sync_time'] is None
    assert value['io'][0]['write_time'] is None
    assert value['databases'][0]['blk_read_time'] is None
    assert raw['wal']['wal_sync_time']==0


def test_enabled_zero_is_real_zero_not_unavailable():
    raw=observation();raw['settings'].update(track_io_timing='on',track_wal_io_timing='on')
    assert normalize(raw)['wal']['wal_sync_time']==0


@pytest.mark.parametrize('version',[150000,170000,180001])
def test_other_major_versions_rejected(version):
    raw=observation();raw['version']=version
    with pytest.raises(ValueError,match='PostgreSQL16'):normalize(raw)


@pytest.mark.parametrize('setting',['fsync','synchronous_commit','full_page_writes'])
def test_weaker_durability_rejected(setting):
    raw=observation();raw['settings'][setting]='off'
    with pytest.raises(ValueError,match='durability'):normalize(raw)


def test_deltas_preserve_units_and_reset_boundaries():
    before=normalize(observation());after=deepcopy(before)
    after['wal']['wal_bytes']=500;after['io'][0]['writes']=13
    d=difference(before,after)
    assert d['wal']['wal_bytes']==400
    assert d['wal']['wal_sync_time'] is None
    assert d['io'][0]['op_bytes']==8192 and d['io'][0]['writes']==3
    after['wal']['stats_reset']='new'
    assert difference(before,after)['wal']['valid'] is False


def test_counter_decrease_and_new_rows_not_zero():
    before=normalize(observation());after=deepcopy(before)
    after['wal']['wal_bytes']=0
    after['io'][0]['context']='vacuum'
    d=difference(before,after)
    assert d['wal']['wal_bytes'] is None
    assert d['io'][0]['valid'] is False


def test_changed_io_unit_invalidates_comparison():
    before=normalize(observation());after=deepcopy(before);after['io'][0]['op_bytes']=4096
    assert difference(before,after)['io'][0]['valid'] is False


def test_linux_diskstats_keep_device_layers_separate():
    d=diskstats('8 0 sda 1 2 3 4 5 6 7 8 9 10 11\n253 0 dm-0 1 2 3 4 5 6 7 8 9 10 11')
    assert d['8:0']['in_flight']==9
    assert d['253:0']['weighted_io_ms']==11
    assert len(d)==2


def test_no_private_activity_details_or_global_reset():
    assert 'pg_stat_activity' in SQL
    for forbidden in ('query,','client_addr','usename','pg_stat_reset','ALTER SYSTEM'):
        assert forbidden not in SQL


@pytest.mark.parametrize('name',['postgres','production-db','noc119-bench-unsafe-db',';rm -rf /'])
def test_non_fixture_database_rejected_before_any_command(name):
    with pytest.raises(ValueError,match='disposable'):database_snapshot(name)


def test_multiline_postgresql_json_is_not_truncated(monkeypatch):
    from types import SimpleNamespace
    import json
    import pg_storage
    monkeypatch.setattr(pg_storage.subprocess,'run',lambda *a,**k:
        SimpleNamespace(returncode=0,stdout='\n'+json.dumps(observation(),indent=2)+'\n'))
    assert database_snapshot('noc140e-storage-0123456789-db')['version']==160014


def test_actual_pg16_statistics_contract_when_disposable_database_supplied():
    import os
    from sqlalchemy import create_engine, text
    url=os.getenv('RF_INTEGRATION_TEST_DATABASE_URL')
    if not url:
        pytest.skip('Disposable PostgreSQL fixture not supplied')
    engine=create_engine(url,pool_size=1,max_overflow=0)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text('SELECT current_database()'))=='nwo_noc'
            value=normalize(connection.scalar(text(SQL)))
            assert len(value['io'])>0
            assert 'wal_fpi' in value['wal']
            assert 'buffers_checkpoint' in value['bgwriter']
            assert 'waits' in value
    finally:
        engine.dispose()
