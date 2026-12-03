"""NOC138 evidence integrity and sustained gate regression tests, no live I/O."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/release'))
from pilot_benchmark import require_soak
from security_inventory import read_reports,compare
from license_inventory import inventory


def evidence():
    return {'sustained':True,'limits':{'backend_cpus':2,'backend_memory_mib':768,'database_cpus':2,'database_memory_mib':1024,'polling_threads':8,'pool_size':10},
        'volume_filesystems':{'postgres':'ext4','monitoring_outbox':'ext4'},'postgres_settings':['fsync=on','full_page_writes=on','synchronous_commit=on'],
        'measured_rounds':60,'target_seconds':15,'target_status':'PASS','records':[{'devices':1000,'sites':40,'concurrency':8,
        'sustained':True,'wall_seconds':1770,'scheduled_interval_seconds':30,'samples_and_unique_receipts':60000,'spool_parent':'explicit_private_volume',
        'rounds':[{'round':n,'samples':1000,'elapsed_seconds':15.,'phase_profile_inclusive':{'durability.fsync':{'calls':3000}}} for n in range(1,61)]}]}


def test_sustained_exact_boundary():require_soak(evidence())


@pytest.mark.parametrize('defect',['missing','slow','nan','samples','receipts','clock','nanclock','tmpfs','durability','resources','fsync','summary'])
def test_sustained_rejects_weakening(defect):
    e=evidence();r=e['records'][0]
    if defect=='missing':r['rounds'].pop()
    elif defect=='slow':r['rounds'][30]['elapsed_seconds']=15.001
    elif defect=='nan':r['rounds'][0]['elapsed_seconds']=float('nan')
    elif defect=='samples':r['rounds'][0]['samples']=999
    elif defect=='receipts':r['samples_and_unique_receipts']=59999
    elif defect=='clock':r['wall_seconds']=1769
    elif defect=='nanclock':r['wall_seconds']=float('nan')
    elif defect=='tmpfs':e['volume_filesystems']['monitoring_outbox']='tmpfs'
    elif defect=='durability':e['postgres_settings'].pop()
    elif defect=='resources':e['limits']['backend_cpus']=4
    elif defect=='fsync':r['rounds'][0]['phase_profile_inclusive']['durability.fsync']['calls']=2999
    elif defect=='summary':e['target_status']='FAIL'
    with pytest.raises(ValueError):require_soak(e)


def test_historical_zip_must_match_retained_checksum(tmp_path):
    p=tmp_path/'untrusted.zip';p.write_bytes(b'wrong artifact')
    with pytest.raises(ValueError,match='checksum'):read_reports(p)


def test_raw_findings_and_absence_are_not_patch_waivers(tmp_path):
    raw={'Metadata':{'ImageID':'sha256:'+'a'*64},'Results':[{'Target':'Ubuntu','Type':'ubuntu','Vulnerabilities':[{'VulnerabilityID':'CVE-SYNTHETIC','PkgName':'sqlite','InstalledVersion':'1','Severity':'LOW','References':['https://example.invalid/vendor']}]}]}
    (tmp_path/'image-0.json').write_text(json.dumps(raw));reports=read_reports(tmp_path)
    assert reports[0]['findings'][0]['raw']==raw['Results'][0]['Vulnerabilities'][0]
    diff=compare(reports,[])
    assert len(diff['removed_rows'])==1 and 'not proof' in diff['warning']


def test_license_unknown_and_copyleft_are_not_approved(tmp_path):
    (tmp_path/'sbom.json').write_text(json.dumps({'spdxVersion':'SPDX-2.3','packages':[{'name':'synthetic','versionInfo':'1','licenseDeclared':'NOASSERTION'},{'name':'synthetic2','licenseDeclared':'GPL-3.0-only'}]}))
    result=inventory([tmp_path]);assert len(result['rows'])==2
    assert all(r['status']=='OPERATOR ACTION REQUIRED' for r in result['rows'])
