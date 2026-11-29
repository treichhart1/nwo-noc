"""Synthetic encrypted FCC snapshot preservation through the existing real recovery harness."""
SEED='''
from datetime import date
from uuid import uuid4
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models.entities import User
from app.signup import crypto
from app.bdc import service as bdc,specs as bdc_specs
from app.bdc.models import Company,Regulation,Fabric,Period,Snapshot
with SessionLocal() as db:
 u=db.scalar(select(User).where(User.role=='admin'))
 c=Company(created_by=u.id);crypto.initialize(c,{'name':'Synthetic FCC recovery sentinel','engineer_qualification':'pending_review'});db.add(c);db.flush()
 r=db.get(Regulation,bdc_specs.SPEC['version'])
 if not r:db.add(Regulation(version=bdc_specs.SPEC['version'],facts=bdc_specs.SPEC,digest=bdc.digest(bdc_specs.SPEC)));db.flush()
 f=Fabric(version='synthetic-recovery-only',as_of=date(2026,6,30),license_reference='Synthetic no restricted Fabric',source_reference='Disposable recovery fixture only',retention_until=date(2099,1,1),counties=['39039'],synthetic=True,created_by=u.id,complete=True);db.add(f);db.flush()
 p=Period(as_of=f.as_of,revision_number=9000,format='locations',company_id=c.id,fabric_id=f.id,spec_version=bdc_specs.SPEC['version'],deadline=date(2026,9,1),deadline_source=bdc_specs.SOURCES['calendar'],created_by=u.id);db.add(p);db.flush()
 bdc.freeze(db,u,p,None);db.commit()
'''
PROBE='''
from sqlalchemy import select
from app.core.database import SessionLocal
from app.signup import crypto
from app.bdc import service as bdc
from app.bdc.models import Fabric,Period,Snapshot
with SessionLocal() as db:
 f=db.scalar(select(Fabric).where(Fabric.version=='synthetic-recovery-only'))
 assert f and f.synthetic and f.frozen
 p=db.scalar(select(Period).where(Period.fabric_id==f.id));assert p.state=='frozen'
 snap=db.scalar(select(Snapshot).where(Snapshot.period_id==p.id))
 payload=crypto.unseal(snap,snap.pii_ciphertext)
 assert bdc.digest(payload)==snap.digest
 assert payload['validation']['fcc_accepted'] is False
 assert payload['fabric']['synthetic'] is True
print('Encrypted FCC snapshot, license metadata and immutable digest preserved')
'''
