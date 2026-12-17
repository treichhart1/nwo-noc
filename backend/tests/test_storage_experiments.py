"""Synthetic protocol rejection tests, never represented as measured performance."""
import sys
from pathlib import Path
from copy import deepcopy
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
import storage_experiments as experiments
from pilot_benchmark import require_durable_profile, main


@pytest.fixture(autouse=True)
def comparison_arithmetic_only(monkeypatch):
    import storage_analysis
    monkeypatch.setattr(storage_analysis,'summarize_trial',lambda r:{'synthetic_unit_only':True})


def reports():
    results=[]
    for profile in experiments.ORDER:
        duration={'A':14,'B':12,'C':14,'D':11.9}[profile]
        results.append({'storage_profile':profile,'backend':'same-backend','postgres':'same-pg',
            'source_commit':'same-source','source_tree':'same-tree','controller_boot_id_sha256':'same-boot',
            'limits':{'same':True},'volume_filesystems':{'same':'ext4'},'storage_fixture_sha256':'same-driver',
            'storage_observations':{'samples':[{'postgres':{'settings':{'same':'value','shared_buffers':'varies','commit_delay':'varies'}}}]},
            'records':[{'rounds':[{'elapsed_seconds':duration,'resources':{'cpu_seconds':10},
                'runtime_diagnostics':{'cpu':{'model':'synthetic-test-model'}}} for _ in range(6)]}]})
    return results


def test_every_trial_in_fixed_order_and_no_automatic_production_acceptance(monkeypatch):
    monkeypatch.setattr(experiments,'require_storage',lambda r:True)
    result=experiments.compare(reports())
    assert result['candidate_for_further_review']=='B' # D improvement too small to add complexity.
    assert not result['production_authorized']
    assert result['profiles']['B']['all_measured_rounds_seconds']==[12]*12
    assert 'COMPLETE QUALIFICATION' in result['decision']


def test_failures_are_not_removed_to_select_candidate(monkeypatch):
    monkeypatch.setattr(experiments,'require_storage',lambda r:True)
    data=reports()
    for report in data:
        if report['storage_profile'] in 'BCD':report['records'][0]['rounds'][0]['elapsed_seconds']=20
    result=experiments.compare(data)
    assert result['candidate_for_further_review'] is None
    assert all(result['profiles'][p]['above15s']==2 for p in 'BCD')


@pytest.mark.parametrize('case',['missing_trial','order','image','boot','source'])
def test_unmatched_or_incomplete_experiment_rejected(monkeypatch,case):
    monkeypatch.setattr(experiments,'require_storage',lambda r:True)
    data=reports()
    if case=='missing_trial':data.pop()
    elif case=='order':data[1],data[2]=data[2],data[1]
    elif case=='image':data[-1]['backend']='different'
    elif case=='boot':data[-1]['controller_boot_id_sha256']='different'
    elif case=='source':data[-1]['source_tree']='different'
    with pytest.raises(ValueError):experiments.compare(data)


def test_storage_diagnostics_cannot_satisfy_original_durability_gate():
    with pytest.raises(ValueError,match='cannot certify'):
        require_durable_profile({'storage_diagnostic':True})


@pytest.mark.parametrize('flag',['--require-target','--soak','--combined-diagnostic','--mature-diagnostic','--six-hour-diagnostic'])
def test_storage_cli_cannot_be_combined_with_acceptance(flag):
    with pytest.raises(SystemExit):main(['--backend','fixture','--postgres','fixture',
        '--output','/tmp/not-created-storage-test.json','--storage-profile','A',flag])


def test_unknown_experiment_rejected_before_docker():
    from pilot_benchmark import measure
    with pytest.raises(ValueError,match='Separate'):
        measure('fixture','fixture',Path('/tmp/not-created.json'),storage_profile='unsafe')


def valid_storage_record():
    settings=dict(shared_buffers='16384',commit_delay='0',commit_siblings='5',
                  wal_buffers='512',block_size='8192',track_io_timing='on',track_wal_io_timing='on',
                  fsync='on',synchronous_commit='on',full_page_writes='on')
    def proof(memory):return dict(cpu_max='200000 100000',memory_max=str(memory),
                                configured_memory=memory,configured_nanocpus=2000000000)
    event=dict(operation='transaction.commit',started_at='synthetic',completed_at='synthetic',
               monotonic_ns=1,duration_ns=1,thread=1,outcome='success')
    rounds=[dict(round=n,samples=1000,elapsed_seconds=16.0,stability=dict(samples=(1000+n)*1000,
        receipts=(1000+n)*1000,leased=0,due=0,outbox=0,incorrect_device_counts=0,
        duplicate_sample_slots=0,incorrect_receipt_devices=0),
        runtime_diagnostics={'pool':dict(checked_out=0,checkouts=1,checkins=1)},
        phase_profile_inclusive={'durability.fsync':{'calls':3000}}) for n in range(1,7)]
    return dict(storage_diagnostic=True,storage_profile='A',verified_backend_source=True,
        source_commit='syntheticunitonly',source_tree='syntheticunitonly',
        limits=dict(backend_cpus=2,backend_memory_mib=768,database_cpus=2,database_memory_mib=1024,polling_threads=8,pool_size=10),
        volume_filesystems=dict(postgres='ext4',monitoring_outbox='ext4'),
        postgres_settings=['fsync=on','synchronous_commit=on','full_page_writes=on'],
        execution_environment=dict(host=dict(cpus=4,cgroup_version='2',cgroup_driver='systemd'),
            containers=dict(backend=proof(768*1024**2),postgres=proof(1024**3))),
        records=[dict(devices=1000,sites=40,concurrency=8,seed_samples_per_device=1000,
            samples_and_unique_receipts=6000,rounds=rounds,
            storage_transaction_events=dict(overflow=False,events=[event]*24000))],
        storage_observations=dict(errors=[],samples=[dict(postgres_container=dict(available=True),
            postgres=dict(version=160016,settings=settings,io=[{'synthetic':True}],
                wal=dict(wal_bytes=1,wal_sync=1,wal_write=1,wal_sync_time=1,wal_write_time=1)))]*2))


def test_slow_diagnostic_is_retained_but_does_not_become_acceptance():
    data=valid_storage_record()
    assert experiments.require_storage(data)
    assert all(r['elapsed_seconds']>15 for r in data['records'][0]['rounds'])
    with pytest.raises(ValueError):require_durable_profile(data)


@pytest.mark.parametrize('case',['fsync','sample','receipt','connection','overflow','private_payload','missing_wal','missing_io','missing_cgroup','different_settings'])
def test_storage_observation_and_integrity_fail_closed(case):
    data=valid_storage_record();row=data['records'][0];last=row['rounds'][-1]
    if case=='fsync':last['phase_profile_inclusive']['durability.fsync']['calls']=2999
    elif case=='sample':last['samples']=999
    elif case=='receipt':last['stability']['receipts']-=1
    elif case=='connection':last['runtime_diagnostics']['pool']['checked_out']=1
    elif case=='overflow':row['storage_transaction_events']['overflow']=True
    elif case=='private_payload':row['storage_transaction_events']['events'][0]['message']='must not appear'
    elif case=='missing_wal':data['storage_observations']['samples'][0]['postgres']['wal']={}
    elif case=='missing_io':data['storage_observations']['samples'][0]['postgres']['io']=[]
    elif case=='missing_cgroup':data['storage_observations']['samples'][0]['postgres_container']['available']=False
    elif case=='different_settings':data['storage_observations']['samples'][0]['postgres']['settings']['commit_delay']='999'
    with pytest.raises(ValueError):experiments.require_storage(data)


def test_full_combined_storage_controls_require_all60_rounds_and_activity():
    from qualification_fixtures import companion
    data=valid_storage_record();data['storage_combined_customers']=500;row=data['records'][0]
    original=deepcopy(row['rounds'][0]);row['rounds']=[]
    for n in range(1,61):
        r=deepcopy(original);r['round']=n;r['stability']['samples']=r['stability']['receipts']=(1000+n)*1000;row['rounds'].append(r)
    row.update(sustained=True,wall_seconds=1780,scheduled_interval_seconds=30,samples_and_unique_receipts=60000,combined_workload=companion(500))
    row['storage_transaction_events']['events']*=10
    assert experiments.require_storage(data)
    row['combined_workload']['fixture_http_requests']=0
    with pytest.raises(ValueError):experiments.require_storage(data)
