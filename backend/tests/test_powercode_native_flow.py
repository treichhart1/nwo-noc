"""Complete installed-profile flow over isolated HTTP fixtures and PostgreSQL."""
import base64
from uuid import uuid4
import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select,func,text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.customers.powercode_read import PowercodeReader
from app.customers import powercode_native_api as api,powercode_service as shared
from app.customers.powercode_models import PowercodeConnection,PowercodeObservation
from app.customers.powercode_contracts import CredentialInput
from app.customers.models import CustomerAccount,CustomerService
from app.notifications.models import NotificationCredential
from app.notifications.secrets import seal
from app.models.entities import User
from app.signup import crypto
from tests.test_support_conversations import pg_database
from tests.powercode_native_fixtures import inventory,CANARY


def test_full_native_flow_auth_backoff_rotation_and_inflight_revocation(pg_database,tmp_path,monkeypatch):
    from app.customers.powercode_routes import native_operation
    from app.customers.powercode_poll import cycle
    engine,_=pg_database
    key=tmp_path/'key';key.write_bytes(Fernet.generate_key());key.chmod(0o600)
    spool=tmp_path/'spool';spool.mkdir()
    for field in ('notifications_vault_key_file','signup_pii_key_file','sms_callback_key_file'):
        monkeypatch.setattr(settings,field,str(key))
    for field,value in {'customer_pii_encryption_enabled':True,'powercode_native_enabled':True,
        'offline_mode':False,'integrations_admin_approved':True,'rf_scheduler_spool_dir':str(spool),
        'powercode_allowed_origins':'https://powercode.synthetic.invalid:444','powercode_allowed_addresses':'192.0.2.80'}.items():
        monkeypatch.setattr(settings,field,value)
    data=inventory();seen=[];mode={'value':'success','key':'synthetic-key-one'}
    def handle(request):
        assert request.method=='GET'
        assert base64.b64decode(request.headers['Authorization'].split()[1]).decode()==mode['key']
        seen.append(request.url.path)
        if mode['value']=='authentication_failure':
            return httpx.Response(401,json={'Error':{'ErrorMessage':CANARY}})
        if mode['value']=='revoke':
            with Session(engine) as revoke:
                from app.customers.powercode_routes import native_disable
                assert native_disable(db=revoke,u=revoke.get(User,actor.id))['disabled']
        rows={
            '/uapi/customer/byStatus':data['accounts'],
            '/uapi/customer/customers':{'customers':data['directory']},
            '/uapi/equipment/equipments':{'equipment':data['equipment']},
            '/uapi/network/sites':{'sites':data['sites']},
        }
        if request.url.path=='/uapi/tickets/tickets':
            page=int(request.url.params['_page']);assert request.url.params['_orderBy']=='TicketID ASC'
            payload={'tickets':data['tickets'][(page-1)*100:page*100],'page':page,'pageSize':100,'totalCount':686}
        else:
            payload=rows[request.url.path]
        return httpx.Response(200,json={'Success':True,'Response':payload})
    def fixture_reader(*args,**kwargs):
        return PowercodeReader(*args,**kwargs,transport=httpx.MockTransport(handle),sleep=lambda _:None)
    monkeypatch.setattr(api,'PowercodeReader',fixture_reader)
    with Session(engine,autoflush=False) as db:
        actor=User(username='native-flow',email='native@example.invalid',password_hash='synthetic',role='admin')
        db.add(actor);db.flush()
        c=PowercodeConnection(id=1,source_key=str(uuid4()),endpoint='https://powercode.synthetic.invalid:444',
            allowed_origin='https://powercode.synthetic.invalid:444',auth_method='powercode_v2_key_only',
            emergency_disabled=False,updated_by=actor.id,native_options={'address':'192.0.2.80','server_timezone':'UTC',
                'configured_unit':'kbps','maxin_direction':'download','reviewed_billing_status':{'Active':'active'}})
        db.add(c);db.add(NotificationCredential(provider='powercode',ciphertext=seal(str(key),mode['key'])));db.commit()
        result=native_operation(db,actor,'synchronize')
        assert result['succeeded'] and result['result']['customers']==429 and result['result']['services']==429
        assert len(seen)==4
        assert result['result']['tickets'] is None
        c.native_state={**c.native_state,'next_attempt':None};db.commit()
        assert native_operation(db,actor,'tickets')['succeeded']
        assert len(seen)==18
        assert db.scalar(select(func.count()).select_from(CustomerAccount))==429
        assert db.scalar(select(func.count()).select_from(CustomerService))==429
        assert db.scalar(select(func.count()).select_from(PowercodeObservation).where(PowercodeObservation.kind=='ticket'))==686
        assert db.execute(text('SELECT phone FROM customer_accounts LIMIT 1')).scalar().startswith('nocpii1v:')
        evidence=db.scalar(select(PowercodeObservation).where(PowercodeObservation.kind=='customer'))
        assert CANARY not in str(crypto.unseal(evidence,evidence.pii_ciphertext))
        before=c.native_state['last_success'];seen.clear()
        # A second immediate request is rejected before HTTP; synthetic fixture
        # scheduling is then advanced explicitly for the next failure scenario.
        assert native_operation(db,actor,'test')['error']=='rate_limited' and seen==[]
        c.native_state={**c.native_state,'next_attempt':None};db.commit()
        mode['value']='authentication_failure'
        failure=native_operation(db,actor,'synchronize')
        assert failure['error']=='authentication_failed' and len(seen)==1
        assert c.native_state['last_success']==before and c.native_state['last_failure_error']=='authentication_failed'
        assert cycle(db)=={'status':'credential_rotation_required'} and len(seen)==1
        shared.credential(db,actor,CredentialInput(value='synthetic-key-two'));db.commit()
        mode.update(value='success',key='synthetic-key-two');seen.clear()
        assert native_operation(db,actor,'test')['succeeded'] and len(seen)==1
        c.native_state={**c.native_state,'next_attempt':None};db.commit()
        mode['value']='revoke';seen.clear()
        assert native_operation(db,actor,'test')['error']=='disabled' and len(seen)==1
        db.refresh(c);assert c.emergency_disabled and c.native_state['last_success']==before
        assert db.scalar(select(func.count()).select_from(CustomerAccount))==429
        assert db.scalar(select(func.count()).select_from(CustomerService))==429
