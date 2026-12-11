"""Unit-only forged records test fail-closed checks; never performance evidence."""
import copy
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
from pilot_benchmark import require_combined,require_acceptance
from test_monitoring_qualification import proof


def report():
    base=copy.deepcopy(proof()['long_duration'])
    base.update(combined_diagnostic=True,combined_result='PASS')
    row=base['records'][0]
    row.update(seed_samples_per_device=1000,concurrency=8,sustained=True,scheduled_interval_seconds=30,wall_seconds=1780,samples_and_unique_receipts=60000)
    row['rounds']=row['rounds'][:60]
    rows=[]
    for count in (500,1000,2500):
        r=copy.deepcopy(row)
        for measured in r['rounds']:measured['combined_customer_mappings']=count
        r['combined_workload']={'customer_mappings':count,'successful_authentications':4,'worker_threads':1,'dashboard_http_concurrency':1,'database_pool_size':1,'pool_checked_out_at_stop':0,'same_backend_resource_limit':True,'fixture_http_requests':24,'errors':[],
            'cycles':[{'dashboard_http_seconds':0.02,'canonical_tickets':1,'summary':{'active_services':count,'active_customers':count,'counts_reconciled':True}} for _ in range(178)]}
        rows.append(r)
    base['records']=rows
    return base


def test_complete_unit_record_and_not_original_acceptance():
    data=report();assert require_combined(data)
    with pytest.raises(ValueError):require_acceptance(data)


@pytest.mark.parametrize('case',['slow','missing_receipt','fsync','connections','customers','duplicate_ticket','unbounded','partial','missing_collection','missing_proof','overlay','profile_label'])
def test_incomplete_or_unsafe_combined_record_rejected(case):
    data=report();row=data['records'][-1];r=row['rounds'][-1];c=row['combined_workload']
    if case=='slow':r['elapsed_seconds']=15.001
    elif case=='missing_receipt':r['stability']['receipts']-=1
    elif case=='fsync':r['phase_profile_inclusive']['durability.fsync']['calls']=0
    elif case=='connections':r['runtime_diagnostics']['pool']['checked_out']=1
    elif case=='customers':c['cycles'][-1]['summary']['active_customers']-=1
    elif case=='duplicate_ticket':c['cycles'][-1]['canonical_tickets']=2
    elif case=='unbounded':c['database_pool_size']=100
    elif case=='partial':row['rounds'].pop()
    elif case=='missing_collection':c['fixture_http_requests']=4
    elif case=='missing_proof':data.pop('execution_environment')
    elif case=='overlay':data['volume_filesystems']['postgres']='overlay'
    elif case=='profile_label':r['combined_customer_mappings']=500
    with pytest.raises(ValueError):require_combined(data)


def test_independent_profiles_require_all_same_images_and_source(tmp_path):
    from combine_workloads import combine
    data=report();paths=[]
    for n,count in enumerate((500,1000,2500)):
        item=copy.deepcopy(data);item['records']=[item['records'][n]];item['combined_single_profile']=count
        require_combined(item,profile=count)
        with pytest.raises(ValueError):require_combined(item)
        path=tmp_path/(str(count)+'.json');path.write_text(__import__('json').dumps(item));paths.append(path)
    combined=combine(paths)
    assert len(combined['records'])==3 and combined['measured_rounds']==180
    assert len(combined['combined_execution_proofs'])==3
    mutated=__import__('json').loads(paths[-1].read_text());mutated['backend']='sha256:'+'f'*64;paths[-1].write_text(__import__('json').dumps(mutated))
    with pytest.raises(ValueError,match='Mixed image'):combine(paths)
    with pytest.raises(ValueError):combine(paths[:2])
