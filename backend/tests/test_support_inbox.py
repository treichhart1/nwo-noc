"""Canonical inbox metadata; actual PostgreSQL and private HTTP boundary."""
import uuid
from types import SimpleNamespace
import pytest
from sqlalchemy import select
from fastapi.testclient import TestClient
from app.main import app
from app.api.deps import current_user
from app.core.database import get_db
from app.customer_support.models import Conversation, Event, InboxState, now
from app.customer_support import engine
from test_support_conversations import context, pg_database

@pytest.fixture
def inbox(context,monkeypatch):
    factory,ids,_=context
    with factory.begin() as db:
        c=db.get(Conversation,ids['conversation']);c.assigned_to=ids['user']
        messages=[Event(conversation_id=c.id,request_key=str(uuid.uuid4()),kind='message',processed_at=now()) for _ in range(2)]
        db.add_all(messages);db.flush();ids['messages']=[m.id for m in messages]
    def sessions():
        with factory() as db:yield db
    user=SimpleNamespace(id=ids['user'],role='admin')
    monkeypatch.setitem(app.dependency_overrides,get_db,sessions)
    monkeypatch.setitem(app.dependency_overrides,current_user,lambda:user)
    with TestClient(app) as http:yield http,factory,ids,user


def test_read_cursor_stars_filters_and_new_messages(inbox):
    http,factory,ids,user=inbox;path='/api/customer-support/conversations';ident=ids['conversation'];resource=path+'/'+ident
    row=http.get(path+'?unread=true').json()['items'][0];assert row['unread_count']==2 and not row['starred']
    assert http.patch(resource+'/inbox',json={'starred':True,'read_through':ids['messages'][0]}).status_code==200
    row=http.get(path+'?starred=true&unread=true&search='+ident[:8]).json()['items'][0];assert row['unread_count']==1 and row['starred']
    assert http.get(path+'?search=%25').json()['items']==[]
    assert http.patch(resource+'/inbox',json={'read_through':ids['messages'][1]}).status_code==200
    assert http.get(path+'?unread=true').json()['items']==[]
    http.patch(resource+'/inbox',json={'read_through':ids['messages'][0]})
    with factory.begin() as db:db.add(Event(conversation_id=ident,request_key=str(uuid.uuid4()),kind='message'))
    assert http.get(path+'?unread=true').json()['items'][0]['unread_count']==1
    assert http.get(path+'?state=closed').json()['items']==[]
    assert http.patch(resource+'/inbox',json={'read_through':99999999}).status_code==422
    assert http.get(path+'?search='+'x'*81).status_code==422
    with factory() as db:assert db.get(InboxState,(ident,user.id)).read_through==ids['messages'][1]


def test_internal_notes_are_encrypted_idempotent_and_not_customer_messages(inbox):
    http,factory,ids,user=inbox;resource='/api/customer-support/conversations/'+ids['conversation'];key=str(uuid.uuid4());body={'text':'Synthetic staff-only investigation note','request_key':key}
    assert http.post(resource+'/notes',json=body).status_code==200
    assert http.post(resource+'/notes',json=body).status_code==200
    assert http.post(resource+'/notes',json={**body,'text':'different'}).status_code==409
    detail=http.get(resource).json();assert len(detail['operator']['internal_notes'])==1
    assert body['text'] not in str(detail['history'])
    with factory() as db:
        c=db.get(Conversation,ids['conversation']);assert body['text'] not in c.operator_ciphertext
        assert len(engine.operator_data(c)['internal_notes'])==1
        assert db.scalar(select(Event).where(Event.conversation_id==c.id,Event.kind=='staff_note')).ciphertext is None
    assert http.get('/api/customer-support/conversations').json()['items'][0]['unread_count']==2


@pytest.mark.parametrize('role',['viewer','technician'])
def test_assignment_scope_never_bypassed_by_inbox_filters_or_notes(inbox,role):
    http,factory,ids,user=inbox;user.role=role
    with factory.begin() as db:db.get(Conversation,ids['conversation']).assigned_to=None
    path='/api/customer-support/conversations';resource=path+'/'+ids['conversation']
    result=http.get(path+'?unread=true&search='+ids['conversation'])
    if role=='viewer':assert result.status_code==403
    else:assert result.status_code==200 and result.json()['items']==[]
    assert http.patch(resource+'/inbox',json={'starred':True}).status_code==404
    assert http.post(resource+'/notes',json={'text':'Synthetic denied note','request_key':str(uuid.uuid4())}).status_code==404


def test_star_and_read_state_are_per_staff_and_pending_requests_remain_unread(inbox):
    from app.models.entities import User
    http,factory,ids,user=inbox;path='/api/customer-support/conversations';resource=path+'/'+ids['conversation']
    assert http.patch(resource+'/inbox',json={'starred':True,'read_through':ids['messages'][-1]}).status_code==200
    with factory.begin() as db:
        other=User(username='synthetic-inbox-other',email='inbox-other@example.invalid',password_hash='synthetic-only',role='operator')
        db.add(other);db.flush();other_id=other.id
        pending=Event(conversation_id=ids['conversation'],request_key=str(uuid.uuid4()),kind='message');db.add(pending);db.flush();pending_id=pending.id
    assert http.patch(resource+'/inbox',json={'read_through':pending_id}).status_code==422
    detail=http.get(resource).json();assert detail['latest_message_id']==ids['messages'][-1]
    assert http.get(path).json()['items'][0]['unread_count']==1
    user.id=other_id;user.role='operator'
    row=http.get(path).json()['items'][0];assert row['unread_count']==3 and not row['starred']
    assert http.get(path+'?starred=true').json()['items']==[]
