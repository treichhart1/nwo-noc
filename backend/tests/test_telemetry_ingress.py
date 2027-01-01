"""Real HTTP/PG ingress validation; source history is never rewritten or trimmed."""
from types import SimpleNamespace
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select,func
from app.main import app
from app.api.deps import current_user
from app.core.database import get_db
from app.models.entities import Device,TelemetrySample
from test_rf_postgres_integration import postgres_db

@pytest.fixture
def client(postgres_db):
    db=postgres_db;device=Device(source='synthetic',external_id='raw-ingress-fixture',name='Synthetic raw-ingress fixture',cpu=0,ram=0);db.add(device);db.commit()
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[current_user]=lambda:SimpleNamespace(role='operator')
    try:
        with TestClient(app,raise_server_exceptions=False) as http:yield http,db,device
    finally:
        app.dependency_overrides.pop(get_db,None);app.dependency_overrides.pop(current_user,None)

@pytest.mark.parametrize('token',['NaN','Infinity','-Infinity','[1,NaN]','{"nested":Infinity}','"\\ud800"','"\\udfff"'])
def test_invalid_raw_json_is_rejected_before_any_state_change(client,token):
    http,db,device=client
    response=http.post(f'/api/devices/{device.id}/telemetry',content='{"cpu_percent":95,"raw_data":{"reading":'+token+'}}',headers={'Content-Type':'application/json'})
    assert response.status_code==422 and 'no sample or device state was changed' in response.text
    db.refresh(device);assert device.cpu==0 and device.last_seen is None
    assert db.scalar(select(func.count()).select_from(TelemetrySample).where(TelemetrySample.device_id==device.id))==0
    assert not db.new and not db.dirty
    assert http.get('/api/devices').status_code==200


def test_valid_large_context_zeroes_symbolic_unknowns_and_unicode_remain_exact(client):
    http,db,device=client
    raw={'large':2**1024,'status':'NaN','unknown':'Infinity','values':[0,None,False,-1e200],'label':'Synthetic \U0001f680'}
    response=http.post(f'/api/devices/{device.id}/telemetry',json={'cpu_percent':0,'ram_percent':0,'raw_data':raw})
    assert response.status_code==201,response.text
    sample=db.scalar(select(TelemetrySample).where(TelemetrySample.device_id==device.id));assert sample and sample.raw_data==raw
    assert response.json()['raw_data']==raw and response.json()['cpu_percent']==0
    db.refresh(device);assert device.cpu==0 and device.ram==0
