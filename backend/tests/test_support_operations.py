"""Canonical on-call acknowledgement and escalation using disposable PostgreSQL."""
from datetime import timedelta
from uuid import uuid4
from sqlalchemy import select,func
import pytest
from fastapi import HTTPException
from app.models.entities import User
from app.customer_support.models import Ticket,TicketActivity,OnCallState,now
from app.customer_support.channel_models import SupportPolicy
from app.customer_support.channel_contracts import SupportConfig,OnCallShift,PriorityRule
from app.customer_support import operations,workspace
from test_support_workspace import ticket,context,pg_database

@pytest.fixture
def rota(ticket):
 f,ids,ref=ticket;at=now()
 with f.begin() as db:
  primary=User(username='synthetic-oncall-primary',email='primary@example.invalid',role='technician',password_hash='synthetic');secondary=User(username='synthetic-oncall-secondary',email='secondary@example.invalid',role='technician',password_hash='synthetic');db.add_all([primary,secondary]);db.flush();ids.update(primary=primary.id,secondary=secondary.id)
  row=db.scalar(select(Ticket).where(Ticket.reference==ref));row.created_at=at-timedelta(minutes=20)
  shifts=[OnCallShift(id=uuid4(),staff_id=staff,starts_at=at-timedelta(hours=1),ends_at=at+timedelta(hours=8),level=level) for staff,level in [(primary.id,1),(secondary.id,2)]]
  cfg=SupportConfig(enabled=True,emergency_disabled=False,numbers={'twilio':'+14195550103'},on_call_enabled=True,on_call_shifts=shifts)
  db.add(SupportPolicy(id=1,config=cfg.model_dump(mode='json'),revision=1,authorized_by=ids['user'],authorized_revision=1,authorization_reference='Synthetic on-call approval',authorized_at=at-timedelta(minutes=1)))
 return f,ids,ref,at


def test_dispatch_acknowledge_dedup_and_reopen_cycle(rota):
 f,ids,ref,at=rota;key=uuid4()
 with f.begin() as db:
  assert operations.dispatch(db,at=at)['dispatched']==1
 with f.begin() as db:
  row=db.scalar(select(Ticket).where(Ticket.reference==ref));assert row.assigned_to==ids['primary'] and row.priority=='normal'
  assert operations.dispatch(db,at=at+timedelta(minutes=1))['dispatched']==0
  operations.acknowledge(db,ref,db.get(User,ids['primary']),key);db.flush()
  operations.acknowledge(db,ref,db.get(User,ids['primary']),key)
  assert db.scalar(select(func.count()).select_from(TicketActivity).where(TicketActivity.kind=='oncall_ack'))==1
 with f.begin() as db:
  assert operations.dispatch(db,at=at+timedelta(minutes=20))['dispatched']==0
  admin=db.get(User,ids['user']);row=db.scalar(select(Ticket).where(Ticket.reference==ref))
  workspace.review(db,row,workspace.Review(revision=row.revision,status='resolved',assigned_to=row.assigned_to,note='Synthetic reviewed resolution',resolution_category='other'),admin)
  workspace.review(db,row,workspace.Review(revision=row.revision,status='reopened',assigned_to=row.assigned_to,note='Synthetic reviewed reopening'),admin)
  state=db.get(OnCallState,ref);assert state.cycle==1 and state.acknowledged_by is None
  with pytest.raises(HTTPException):operations.acknowledge(db,ref,admin,key)


def test_unacknowledged_escalation_uses_reviewed_shift_and_keeps_customer_priority(rota):
 f,ids,ref,at=rota
 with f.begin() as db:assert operations.dispatch(db,at=at)['dispatched']==1
 with f.begin() as db:
  assert operations.dispatch(db,at=at+timedelta(minutes=15))['dispatched']==1
  row=db.scalar(select(Ticket).where(Ticket.reference==ref));assert row.assigned_to==ids['secondary'] and row.priority=='normal'
  with pytest.raises(HTTPException):operations.acknowledge(db,ref,db.get(User,ids['primary']),uuid4())
 with f.begin() as db:assert operations.dispatch(db,at=at+timedelta(minutes=16))['dispatched']==0


def test_priority_policy_expiry_and_missing_coverage_are_not_guessed(rota):
 f,ids,ref,at=rota
 with f.begin() as db:
  p=db.get(SupportPolicy,1);cfg=SupportConfig.model_validate(p.config);cfg.priority_rules=[PriorityRule(customer_id=ids['customer'],category='business',reference='Synthetic business review',expires_at=at+timedelta(days=1))]
  p.config=cfg.model_dump(mode='json');row=db.scalar(select(Ticket).where(Ticket.reference==ref))
  assert operations.status(db,row,cfg,at)['priority_policy']['ack_minutes']==5
  assert operations.status(db,row,cfg,at+timedelta(days=2))['priority_policy']['ack_minutes']==15
  cfg.on_call_shifts=[];p.config=cfg.model_dump(mode='json')
  assert operations.dispatch(db,at=at)['dispatched']==0
  assert row.assigned_to is None


def test_overlapping_or_naive_shifts_rejected():
 at=now();s=OnCallShift(id=uuid4(),staff_id=1,starts_at=at,ends_at=at+timedelta(hours=1))
 with pytest.raises(ValueError):SupportConfig(on_call_shifts=[s,s.model_copy(update={'id':uuid4()})])
 with pytest.raises(ValueError):OnCallShift(id=uuid4(),staff_id=1,starts_at=at.replace(tzinfo=None),ends_at=at+timedelta(hours=1))


def test_inactive_acknowledging_staff_cannot_stop_escalation(rota):
 f,ids,ref,at=rota
 with f.begin() as db:
  assert operations.dispatch(db,at=at)['dispatched']==1
  operations.acknowledge(db,ref,db.get(User,ids['primary']),uuid4())
 with f.begin() as db:
  db.get(User,ids['primary']).is_active=False;db.flush()
  row=db.scalar(select(Ticket).where(Ticket.reference==ref));cfg=SupportConfig.model_validate(db.get(SupportPolicy,1).config)
  assert not operations.status(db,row,cfg,at)['acknowledged']
  assert operations.dispatch(db,at=at+timedelta(minutes=15))['dispatched']==1
  assert row.assigned_to==ids['secondary'] and row.priority=='normal'
