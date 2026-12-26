"""Actual policy HTTP validation, append-only evidence and financial isolation."""
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.database import get_db
from app.api.deps import current_user
from app.customer_support.models import now
from test_support_conversations import context,pg_database

@pytest.fixture
def policy_api(context,monkeypatch):
 f,ids,_=context;user=SimpleNamespace(id=ids['user'],role='admin')
 def session():
  with f() as db:yield db
 monkeypatch.setitem(app.dependency_overrides,get_db,session);monkeypatch.setitem(app.dependency_overrides,current_user,lambda:user)
 with TestClient(app) as http:yield http,f,ids,user


def test_registration_history_and_concurrent_policy_edits(policy_api):
 http,f,ids,user=policy_api
 r=http.get('/api/customer-support/settings');assert r.status_code==200
 cfg=r.json()['config'];revision=r.json()['revision']
 observation={'id':str(uuid4()),'provider':'twilio','number':'+14195550103','scheme':'a2p_10dlc','status':'approved','evidence_reference':'Synthetic provider approval document only','observed_at':(now()-timedelta(seconds=1)).isoformat()}
 cfg['registration_records']=[observation]
 assert http.put('/api/customer-support/settings',json=cfg,headers={'If-Match':str(revision)}).status_code==200
 saved=http.get('/api/customer-support/settings').json();assert saved['authorized'] is False if 'authorized' in saved else saved['revision']==1
 assert http.put('/api/customer-support/settings',json=cfg,headers={'If-Match':str(revision)}).status_code==409
 cfg['registration_records'][0]['status']='suspended'
 assert http.put('/api/customer-support/settings',json=cfg,headers={'If-Match':'1'}).status_code==409
 cfg=saved['config'];cfg['registration_records'].append({**observation,'id':str(uuid4()),'status':'suspended','observed_at':now().isoformat()})
 assert http.put('/api/customer-support/settings',json=cfg,headers={'If-Match':'1'}).status_code==200
 result=http.get('/api/customer-support/settings').json();assert len(result['config']['registration_records'])==2
 assert result['config']['registration_records'][0]['status']=='approved'


def test_settings_and_financial_correlation_require_correct_roles(policy_api):
 http,f,ids,user=policy_api
 r=http.get('/api/customer-support/operations/correlation');assert r.status_code==200,r.text
 data=r.json();assert data['churn_rate'] is None and data['visible_services']>=1
 own=next(r for r in data['items'] if r['service_id']==ids['service']);assert own['current_recurring_charge'] is None and own['source_freshness']=='current'
 user.role='operator'
 for path in ['/api/customer-support/settings','/api/customer-support/operations/correlation','/api/customer-support/operations/messages']:
  assert http.get(path).status_code==403


def test_registration_future_and_invalid_staff_rejected(policy_api):
 http,f,ids,user=policy_api;cfg=http.get('/api/customer-support/settings').json()['config']
 cfg['registration_records'].append({'id':str(uuid4()),'provider':'twilio','number':'+14195550103','scheme':'a2p_10dlc','status':'approved','evidence_reference':'Synthetic future evidence','observed_at':(now()+timedelta(days=1)).isoformat()})
 assert http.put('/api/customer-support/settings',json=cfg).status_code==422
 cfg=http.get('/api/customer-support/settings').json()['config'];cfg['on_call_shifts']=[{'id':str(uuid4()),'staff_id':9999999,'starts_at':now().isoformat(),'ends_at':(now()+timedelta(hours=2)).isoformat(),'level':1}]
 assert http.put('/api/customer-support/settings',json=cfg).status_code==422


def test_erased_ticket_not_offered_as_actionable_on_call_work(policy_api):
 from app.customer_support.models import Ticket
 http,f,ids,user=policy_api;reference='NWO-'+uuid4().hex[:16].upper()
 with f.begin() as db:
  db.add(Ticket(submission_key=str(uuid4()),digest='0'*64,reference=reference,wrapped_key='',pii_ciphertext='',customer_id=ids['customer'],service_id=ids['service'],status='open',priority='normal',revision=1))
 response=http.get('/api/customer-support/operations');assert response.status_code==200
 assert reference not in [r['reference'] for r in response.json()['tickets']]
 assert http.post('/api/customer-support/operations/tickets/'+reference+'/acknowledge',json={'request_key':str(uuid4())}).status_code==404
