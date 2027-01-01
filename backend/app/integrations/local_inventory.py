"""Reviewed native equipment inventory, never discovery or collector activation.

Any vendor: equipment that UISP does not know, such as a switch, UPS or sensor,
has no other supported way into the inventory. A row without a vendor is MikroTik.
A row names its existing site by record ID or by the exact name on the Sites screen.

Uses canonical Device/IntegrationBinding records and the UISP reconciliation lock.
No source snapshot, contact information, credentials or device commands are read.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from sqlalchemy import select, text
from app.core_readonly_policy import management_address
from app.integrations.imports import apply, binding
from app.models.entities import AuditLog, Device, Integration, Site, User


def text_field(value,maximum):
    return isinstance(value,str) and 1<=len(value)<=maximum and value==value.strip() and not any(ord(c)<32 or ord(c)==127 for c in value)


def vendor(row):
    return row.get('vendor','MikroTik')


def validate(raw):
    if len(raw)>262144:
        raise ValueError('Bounded native inventory required')
    value=json.loads(raw)
    if not isinstance(value,dict) or set(value)!={'format','devices'} or value['format']!='noc-native-inventory-v1':
        raise ValueError('Reviewed native inventory format required')
    rows=value['devices']
    if not isinstance(rows,list) or not 1<=len(rows)<=256:
        raise ValueError('One to256 explicitly named devices required')
    ids,addresses=set(),set()
    for row in rows:
        if not isinstance(row,dict) or set(row)-{'vendor'} not in ({'external_id','name','address','site_id'},{'external_id','name','address','site'}):
            raise ValueError('Exact native metadata fields required')
        if not isinstance(row['external_id'],str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,120}',row['external_id']):
            raise ValueError('Stable operator equipment reference required')
        if not isinstance(row['name'],str) or not 1<=len(row['name'])<=255 or any(ord(c)<32 or ord(c)==127 for c in row['name']):
            raise ValueError('Bounded equipment name required')
        if not text_field(vendor(row),120):
            raise ValueError('Bounded equipment vendor required')
        address=management_address(row['address'])
        if 'site' in row:
            if not text_field(row['site'],255):
                raise ValueError('Existing canonical site required')
        elif type(row['site_id']) is not int or row['site_id']<1:
            raise ValueError('Existing canonical site required')
        if row['external_id'] in ids or address in addresses:
            raise ValueError('Duplicate equipment reference or management address')
        ids.add(row['external_id']);addresses.add(address)
    return rows


def import_inventory(db,raw,*,administrator,approved_sha256=None):
    rows=validate(raw)
    if db.get_bind().dialect.name!='postgresql':
        raise ValueError('Transactional PostgreSQL inventory required')
    db.execute(text("SET LOCAL statement_timeout='5000ms'"))
    actor=db.scalar(select(User).where(User.username==administrator,User.role=='admin',User.is_active.is_(True)))
    if not actor:
        raise PermissionError('Existing active administrator required')
    digest=hashlib.sha256(raw).hexdigest()
    if approved_sha256 is not None and approved_sha256!=digest:
        raise ValueError('Inventory bytes changed after review')
    if not db.scalar(text('SELECT pg_try_advisory_xact_lock(860001)')):
        raise ValueError('Inventory reconciliation already active')
    if db.scalar(select(Integration.id).where(Integration.name=='operator-native')) is None:
        db.add(Integration(name='operator-native',status='operator_inventory'))
        db.flush()
    now=datetime.now(timezone.utc);result=[];created=0
    for row in rows:
        site=db.scalar(select(Site).where(Site.name==row['site'])) if 'site' in row else db.get(Site,row['site_id'])
        if site is None:
            raise ValueError('Site association requires review')
        link=binding(db,'operator-native','device',row['external_id'])
        linked=db.get(Device,link.device_id) if link else None
        matches=db.scalars(select(Device).where(Device.ip_address==row['address']).with_for_update()).all()
        if len(matches)>1:
            raise ValueError('Ambiguous management address')
        device=matches[0] if matches else None
        if link is not None and (linked is None or linked is not device):
            raise ValueError('Stable identity or management address changed; review existing record')
        if device is not None:
            if (device.vendor or '').casefold()!=vendor(row).casefold() or device.wisp_site_id!=site.id or not device.enabled or not device.authorized:
                raise ValueError('Existing equipment identity, site or authorization conflict')
            # Never overwrite operator/source metadata, permissions or associations.
            values={}
        else:
            values={'name':row['name'],'ip_address':row['address'],'vendor':vendor(row),
                    'wisp_site_id':site.id,'enabled':True,'authorized':True,
                    'monitor_enabled':False,'status':'unknown'}
            created+=1
        if link is None:
            device,_=apply(db,'operator-native','device',row['external_id'],values,now,existing=device)
        result.append({'external_id':row['external_id'],'device_id':device.id})
    if approved_sha256 is not None:
        if not db.scalar(select(AuditLog.id).where(AuditLog.action=='monitoring.operator_inventory',AuditLog.details['source_sha256'].as_string()==digest).limit(1)):
            db.add(AuditLog(user_id=actor.id,action='monitoring.operator_inventory',entity_type='device',entity_id='native-fleet',
                           details={'source_sha256':digest,'devices':len(rows),'created':created,'network_access':False,'collector_activation':False}))
        db.commit()
    else:
        db.rollback()
    return {'status':'committed' if approved_sha256 is not None else 'preview','source_sha256':digest,
            'devices':result,'created':created,'network_access':False,'collector_activation':False,
            'preview_ids_are_provisional':approved_sha256 is None}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--administrator',required=True);p.add_argument('--approve-sha256')
    args=p.parse_args()
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        result=import_inventory(db,sys.stdin.buffer.read(262145),administrator=args.administrator,approved_sha256=args.approve_sha256)
    print(json.dumps(result))


if __name__=='__main__':
    try:main()
    except Exception:
        print('{"status":"rejected","reason":"invalid_native_inventory_authorization_or_conflict","network_access":false}')
        raise SystemExit(1)
