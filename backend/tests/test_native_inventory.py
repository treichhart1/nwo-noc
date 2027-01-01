"""Canonical equipment enrollment: synthetic fixtures, no network access."""
import hashlib
import json
import pytest
from sqlalchemy import select,func
from app.integrations.local_inventory import validate,import_inventory
from app.models.entities import User,Site,Device,AuditLog,IntegrationBinding
from test_rf_postgres_integration import postgres_db


def data(site):
    return {'format':'noc-native-inventory-v1','devices':[{'external_id':'native-'+str(i),'name':'Synthetic router '+str(i),'address':'192.0.2.'+str(i),'site_id':site} for i in (1,2)]}


def setup(db):
    db.add(User(username='inventory-admin',email='native@example.invalid',password_hash='synthetic-only',role='admin'))
    site=Site(name='Synthetic native site');db.add(site);db.commit()
    return data(site.id)


def call(db,value,*,apply=False,actor='inventory-admin',digest=None):
    raw=json.dumps(value).encode()
    return import_inventory(db,raw,administrator=actor,approved_sha256=(digest or hashlib.sha256(raw).hexdigest()) if apply else None)


def test_preview_apply_replay_and_metadata_preservation(postgres_db):
    db=postgres_db;value=setup(db)
    assert call(db,value)['status']=='preview'
    assert db.scalar(select(func.count()).select_from(Device))==0
    applied=call(db,value,apply=True)
    assert applied['created']==2 and applied['network_access'] is False and applied['collector_activation'] is False
    ids=[r['device_id'] for r in applied['devices']]
    first=db.get(Device,ids[0]);first.name='Reviewed local change';db.commit()
    replay=call(db,value,apply=True)
    assert replay['devices']==applied['devices'] and replay['created']==0
    db.expire_all();assert db.get(Device,ids[0]).name=='Reviewed local change'
    assert all(db.get(Device,i).vendor=='MikroTik' and db.get(Device,i).status=='unknown' and not db.get(Device,i).monitor_enabled for i in ids)
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action=='monitoring.operator_inventory'))==1
    assert db.scalar(select(func.count()).select_from(IntegrationBinding).where(IntegrationBinding.integration=='operator-native'))==2


def test_existing_uisp_identity_reused_without_source_or_association_changes(postgres_db):
    db=postgres_db;value=setup(db)
    first=value['devices'][0]
    existing=Device(source='uisp',external_id='source-id',name='Canonical existing',vendor='MikroTik',ip_address=first['address'],wisp_site_id=first['site_id'],authorized=True,enabled=True)
    db.add(existing);db.commit();ident=existing.id
    result=call(db,value,apply=True)
    assert result['created']==1 and result['devices'][0]['device_id']==ident
    db.expire_all();row=db.get(Device,ident)
    assert (row.source,row.external_id,row.name)==('uisp','source-id','Canonical existing')


@pytest.mark.parametrize('kind',['actor','digest','site','address','duplicate','extra','credential','vendor','disabled','identity_change','role','inactive','ambiguous'])
def test_rejected_inventory_is_atomic(postgres_db,kind):
    db=postgres_db;value=setup(db)
    options={'apply':True}
    if kind=='actor':options['actor']='not-an-administrator'
    elif kind=='digest':options['digest']='0'*64
    elif kind=='site':value['devices'][1]['site_id']=2147483647
    elif kind=='address':value['devices'][1]['address']='127.0.0.1'
    elif kind=='duplicate':value['devices'][1]['address']=value['devices'][0]['address']
    elif kind=='extra':value['devices'][1]['monitor_enabled']=True
    elif kind=='credential':value['devices'][1]['password']='must-not-be-accepted'
    elif kind in ('role','inactive'):
        actor=db.scalar(select(User).where(User.username=='inventory-admin'))
        if kind=='role':actor.role='technician'
        else:actor.is_active=False
        db.commit()
    elif kind=='ambiguous':
        row=value['devices'][1]
        db.add_all([Device(source='source'+str(i),external_id='same-address',name='Ambiguous',vendor='MikroTik',ip_address=row['address'],wisp_site_id=row['site_id'],enabled=True,authorized=True) for i in (1,2)]);db.commit()
    elif kind in ('vendor','disabled'):
        row=value['devices'][1]
        db.add(Device(source='uisp',external_id='conflict',name='Existing conflict',vendor='Other' if kind=='vendor' else 'MikroTik',ip_address=row['address'],wisp_site_id=row['site_id'],enabled=kind!='disabled',authorized=True));db.commit()
    elif kind=='identity_change':
        call(db,value,apply=True);value['devices'][1]['address']='192.0.2.99'
    before=db.scalar(select(func.count()).select_from(Device))
    with pytest.raises((PermissionError,ValueError)):call(db,value,**options)
    db.rollback()
    assert db.scalar(select(func.count()).select_from(Device))==before


def test_equipment_of_another_vendor_can_be_enrolled_for_snmp_and_icmp(postgres_db):
    # UISP does not know a UPS or switch. Without this import the signed SNMP and
    # ICMP scope has no inventory record to match, and the worker refuses to start.
    db=postgres_db;value=setup(db);value['devices'][1]['vendor']='Example UPS'
    site=value['devices'][1].pop('site_id');value['devices'][1]['site']='Synthetic native site'
    applied=call(db,value,apply=True);ids=[r['device_id'] for r in applied['devices']]
    router,ups=(db.get(Device,i) for i in ids)
    assert (router.vendor,ups.vendor)==('MikroTik','Example UPS')
    assert ups.wisp_site_id==site
    assert ups.enabled and ups.authorized and not ups.monitor_enabled and ups.status=='unknown' and ups.ip_address=='192.0.2.2'
    assert call(db,value,apply=True)['devices']==applied['devices']
    value['devices'][1]['vendor']='Another vendor'
    with pytest.raises(ValueError):call(db,value,apply=True)
    db.rollback();assert db.get(Device,ids[1]).vendor=='Example UPS'
    value['devices'][1]|={'vendor':'Example UPS','site':'Unknown site'}
    with pytest.raises(ValueError):call(db,value,apply=True)
    db.rollback()
    value['devices'][1]|={'site':'Synthetic native site','site_id':site}
    with pytest.raises(ValueError):call(db,value,apply=True)


@pytest.mark.parametrize('vendor',['',' ',' padded','x'*121,'line\nbreak',None,7])
def test_vendor_is_bounded_text(vendor):
    value=data(1);value['devices'][0]['vendor']=vendor
    with pytest.raises(ValueError):validate(json.dumps(value).encode())


def test_native_contract_bounded_and_no_implicit_device_fields():
    with pytest.raises(ValueError):validate(b'x'*262145)
    value=data(1);value['devices']*=129
    with pytest.raises(ValueError):validate(json.dumps(value).encode())
