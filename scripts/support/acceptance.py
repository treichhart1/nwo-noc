"""Actual compiled UI + ASGI + isolated PostgreSQL + worker acceptance, synthetic only."""
import argparse, functools, http.client, http.server, json, os, secrets, subprocess, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from sqlalchemy import create_engine, text, select
from sqlalchemy.engine import make_url
from cryptography.fernet import Fernet

ROOT=Path(__file__).resolve().parents[2]

def main():
    p=argparse.ArgumentParser();p.add_argument('--isolated-synthetic',action='store_true',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--phase03',action='store_true');p.add_argument('--phase04',action='store_true');a=p.parse_args();a.phase03=a.phase03 or a.phase04
    base=make_url(os.environ['SUPPORT_INTEGRATION_DB_URL'])
    if base.host not in {'localhost','127.0.0.1'}:raise ValueError('Loopback disposable PostgreSQL controller required')
    a.output.mkdir(parents=True,exist_ok=True)
    runtime=a.output/'.private';runtime.mkdir(mode=0o700,exist_ok=True)
    key=runtime/'key';key.write_bytes(Fernet.generate_key());key.chmod(0o600)
    name='supportgui_'+uuid4().hex;role='supportpub_'+uuid4().hex;password=secrets.token_urlsafe(32)
    control=create_engine(base,isolation_level='AUTOCOMMIT',hide_parameters=True)
    processes=[];servers=[];logs=[]
    target=base.set(database=name)
    env={**os.environ,'DATABASE_URL':target.render_as_string(hide_password=False),'SECRET_KEY':secrets.token_urlsafe(40),'ADMIN_PASSWORD':secrets.token_urlsafe(32),'APP_ENV':'staging','OFFLINE_MODE':'true','SYNTHETIC_MONITORING_ENABLED':'true','SIGNUP_PUBLIC_ENABLED':'true','SIGNUP_PUBLIC_TEST_MODE':'true','SIGNUP_PUBLIC_ORIGIN':'http://127.0.0.1:19080','SIGNUP_TURNSTILE_MODE':'fixture','SIGNUP_PII_KEY_FILE':str(key),'CUSTOMER_SUPPORT_ENABLED':'true','CUSTOMER_SUPPORT_WORKER_ENABLED':'true'}
    if a.phase03:
        for variable in ['NOTIFICATIONS_VAULT_KEY_FILE','SMS_CALLBACK_KEY_FILE','EMAIL_CALLBACK_KEY_FILE']:
            path=runtime/variable;path.write_bytes(Fernet.generate_key());path.chmod(0o600);env[variable]=str(path)
        env['CUSTOMER_SUPPORT_DELIVERY_FIXTURE']='true'
    private=None
    try:
        with control.connect() as c:c.execute(text('CREATE DATABASE "'+name+'"'))
        subprocess.run([sys.executable,'-m','alembic','upgrade','head'],cwd=ROOT/'backend',env=env,check=True)
        os.environ.update(env);sys.path.insert(0,str(ROOT/'backend'))
        from sqlalchemy.orm import Session
        from app.models.entities import User,Site,Device,TelemetrySample,Incident
        from app.customers.models import CustomerAccount,CustomerService,IncidentCustomer
        from app.down_detector.models import OutageState,OutageEpisode
        from app.customer_support.models import now
        from datetime import timedelta
        from app.core.security import hash_password
        private=create_engine(target,hide_parameters=True)
        with Session(private) as db:
            db.add(User(username='admin',email='admin@example.invalid',password_hash=hash_password(env['ADMIN_PASSWORD']),role='admin'))
            if a.phase04:db.add(User(username='synthetic-technician',email='technician@example.invalid',password_hash=hash_password(env['ADMIN_PASSWORD']),role='technician'))
            services=[]
            for i in range(3 if a.phase03 else 2):
                s=Site(name=['Synthetic Bowling Green POP','Synthetic Defiance POP','Synthetic Napoleon POP'][i]);db.add(s);db.flush()
                d=Device(source='synthetic',external_id=f'support-radio-{i}',name=f'Synthetic subscriber radio {i}',ip_address=f'10.254.0.{i+1}',wisp_site_id=s.id,monitor_status='up',monitor_last_checked_at=now());db.add(d)
                c=CustomerAccount(external_id=f'SYNTHETIC-{i+1}',name='Synthetic support customer',phone=f'+1419555010{i}',email=f'support{i}@example.invalid',source_updated_at=now(),last_synced_at=now());
                if a.phase04 and i==2:c.sms_consent='granted';c.consent_record='SYNTHETIC-GUI-CONSENT';c.communication_preference='sms'
                db.add(c);db.flush()
                v=CustomerService(external_id=f'support-service-{i}',customer_id=c.id,status='active',service_type='wireless',mapping_state='verified',site_id=s.id,device_id=d.id,source_updated_at=now(),last_synced_at=now());db.add(v);db.flush();services.append(v.id)
                db.add(TelemetrySample(device_id=d.id,sampled_at=now(),latency_ms=12,packet_loss_percent=0,signal_dbm=-58,raw_data={}))
                if i==1:
                    inc=Incident(title='Synthetic confirmed backhaul outage',site_id=s.id);db.add(inc);db.flush()
                    state=OutageState(key=f'site:{s.id}',kind='site',target_id=s.id,site_id=s.id,first_seen=now(),last_seen=now(),state='down');db.add(state);db.flush()
                    db.add(OutageEpisode(key=state.key,incident_id=inc.id,status='active',classification='backhaul',confidence='confirmed',started_at=now(),confirmed_at=now(),evidence={'synthetic':True}))
                    db.add(IncidentCustomer(incident_id=inc.id,service_id=v.id,classification='confirmed',evidence={'synthetic':True},evaluated_at=now()))
            db.commit()
        capture_stop=threading.Event()
        if a.phase03:
            from app.customer_support.channel_models import SupportPolicy,SupportKnowledge,SupportEnvelope
            from app.customer_support.channel_contracts import SupportConfig
            from app.notifications.sms_models import SMSProviderConfig
            from app.notifications.models import NotificationCredential,NotificationDelivery
            from app.notifications.secrets import seal
            from app.notifications.sms_identity import contact_hash
            from app.customer_support.channels import unlock
            with Session(private) as db:
                actor=db.scalar(select(User).where(User.username=='admin'))
                config={'sender':'+14195550101','approved_senders':['+14195550101','+14195550103'],'support_senders':['+14195550103'],
                    'account_sid':'AC'+'1'*32,'service_id':'MG'+'2'*32,'callback_url':'https://callbacks.example.invalid/callbacks/sms/twilio','callbacks_enabled':True,
                    'registration_reference':'SYNTHETIC ONLY','recipient_hashes':[contact_hash('+1419555010'+str(i)) for i in range(3)],'currency':'USD','price_per_segment_microunits':1,
                    'daily_limit_microunits':1000000,'monthly_limit_microunits':10000000}
                db.add(SMSProviderConfig(name='twilio',config=config,enabled=True,live_authorized=False,webhook_ciphertext=seal(env['SMS_CALLBACK_KEY_FILE'],'synthetic-support03-signature-key')))
                db.add(NotificationCredential(provider='sms.native.twilio',ciphertext=seal(env['NOTIFICATIONS_VAULT_KEY_FILE'],json.dumps({'api_key_sid':'SK'+'3'*32,'api_key_secret':'synthetic-no-account'}))))
                cfg=SupportConfig(enabled=True,emergency_disabled=False,numbers={'twilio':'+14195550103'},automatic_verification=True,sms_replies=True,
                    ai_enabled=True,ai_provider='local_ollama',ai_model='synthetic-language-fixture',ai_cost_per_call_microunits=1,ai_daily_budget_microunits=1000,
                    after_hours='approved_guidance',per_customer_daily_messages=50).model_dump()
                db.add(SupportPolicy(id=1,config=cfg,revision=1,authorized_by=actor.id,authorized_revision=1,authorization_reference='SYNTHETIC OFFLINE FIXTURE',authorized_at=now()))
                db.add(SupportKnowledge(topic='scope',text='Are all your devices affected, or only one? You can request human help at any time.',source='Synthetic approved company support knowledge',approved_by=actor.id))
                db.commit()
                if a.phase04:
                    from app.notifications import service as notify
                    from app.notifications.contracts import PlanRequest,Evidence
                    inc=db.scalar(select(Incident).where(Incident.title=='Synthetic confirmed backhaul outage'))
                    inc.started_at=now()-timedelta(minutes=10);db.flush()
                    source=notify.create_plan(db,PlanRequest(incident_id=inc.id,evidence=Evidence(reference='SYNTHETIC-CONFIRMED-FIXTURE',event_type='backhaul_outage',confirmed=True)),actor.id)
                    notify.approve(db,source.id,actor.id,expected_fingerprint=source.fingerprint)
                    env['SUPPORT_FIXTURE_OUTAGE_PLAN']=str(source.id);db.commit()

            codes_file=runtime/'fixture-delivery.json'
            def capture_deliveries():
                while not capture_stop.wait(.2):
                    try:
                        with Session(private) as db:
                            records=[]
                            for e in db.scalars(select(SupportEnvelope).join(NotificationDelivery,NotificationDelivery.id==SupportEnvelope.delivery_id).where(NotificationDelivery.state=='simulated')):
                                value=unlock(e.ciphertext);records.append({'conversation':e.conversation_id,'destination':value['destination'],'purpose':e.purpose,'body':value['body']})
                            temporary=runtime/'fixture-delivery.tmp';temporary.write_text(json.dumps(records));temporary.chmod(0o600);os.replace(temporary,codes_file)
                    except Exception:
                        # Fixture remains unavailable, never invent a delivery or expose private errors.
                        pass
            threading.Thread(target=capture_deliveries,daemon=True).start()
        from psycopg import sql
        with control.connect() as c:
            raw=c.connection.driver_connection
            raw.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(role),sql.Literal(password)))
        with private.begin() as c:
            c.execute(text('GRANT USAGE ON SCHEMA public TO "'+role+'"'))
            c.execute(text('GRANT SELECT,INSERT,UPDATE ON signup_public_budgets TO "'+role+'"'))
            for fn in ['noc_support_public_options()','noc_support_start(text,text,text,text)','noc_support_handoff(text,text,text)','noc_support_request_code(text,text)','noc_support_session(text)','noc_support_verify(text,text)','noc_support_message(text,text,text,text)','noc_support_submit(text,text,text,text,text)']:
                c.execute(text('GRANT EXECUTE ON FUNCTION public.'+fn+' TO "'+role+'"'))
        def launch(args,extra=None):
            log=open(runtime/f'process-{len(processes)}.log','w');logs.append(log)
            processes.append(subprocess.Popen([sys.executable,*args],cwd=ROOT/'backend',env={**env,**(extra or {})},stdout=log,stderr=log))
        launch(['-m','uvicorn','app.main:app','--host','127.0.0.1','--port','19083','--no-access-log'])
        public_url=target.set(username=role,password=password).render_as_string(hide_password=False)
        launch(['-m','uvicorn','app.signup.public_app:app','--host','127.0.0.1','--port','19082','--no-access-log'],{'DATABASE_URL':public_url})
        launch(['-m','app.customer_support.worker'])
        if a.phase03: launch(['-m','uvicorn','app.notifications.sms_gateway:app','--host','127.0.0.1','--port','19084','--no-access-log'],{'SMS_CALLBACK_GATEWAY_ENABLED':'true'})
        class Proxy(http.server.SimpleHTTPRequestHandler):
            def log_message(self,*args):pass
            def route(self):
                public=self.server.server_port==19080
                path=urlsplit(self.path).path
                if path.startswith('/public/') if public else path.startswith('/api/'):
                    n=int(self.headers.get('Content-Length','0'))
                    if n>32000:self.send_error(413);return
                    conn=http.client.HTTPConnection('127.0.0.1',19082 if public else 19083,timeout=15)
                    headers={k:v for k,v in self.headers.items() if k.lower() not in {'host','connection'}}
                    conn.request(self.command,self.path,self.rfile.read(n) if n else None,headers);r=conn.getresponse();data=r.read()
                    self.send_response(r.status)
                    for k,v in r.getheaders():
                        if k.lower() not in {'content-length','connection','transfer-encoding'}:self.send_header(k,v)
                    self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);conn.close();return
                if path.startswith(('/api/','/public/')):self.send_error(404);return
                if self.command!='GET':self.send_error(405);return
                super().do_GET()
            do_GET=route;do_POST=route;do_PATCH=route;do_PUT=route
        for port,directory in [(19080,'dist-signup'),(19081,'dist')]:
            server=http.server.ThreadingHTTPServer(('127.0.0.1',port),functools.partial(Proxy,directory=str(ROOT/'frontend'/directory)));servers.append(server);threading.Thread(target=server.serve_forever,daemon=True).start()
        for port,path in [(19083,'/health'),(19082,'/public/support/config')]:
            for _ in range(100):
                try:
                    c=http.client.HTTPConnection('127.0.0.1',port,timeout=1);c.request('GET',path);r=c.getresponse();r.read();c.close()
                    if r.status==200:break
                except OSError:pass
                time.sleep(.2)
            else:raise RuntimeError('Synthetic application startup failed; private logs retained locally')
        subprocess.run(['node',str(ROOT/('frontend/tests/support04-acceptance.mjs' if a.phase04 else 'frontend/tests/support03-acceptance.mjs' if a.phase03 else 'frontend/tests/support-acceptance.mjs'))],cwd=ROOT/'frontend',env={**os.environ,'SUPPORT_PREVIEW_OUTPUT':str(a.output.resolve()),'SUPPORT_FIXTURE_PASSWORD':env['ADMIN_PASSWORD'],'SUPPORT_FIXTURE_SERVICES':json.dumps(services),'SUPPORT_FIXTURE_CODES_FILE':str(runtime/'fixture-delivery.json'),'SUPPORT_FIXTURE_OUTAGE_PLAN':env.get('SUPPORT_FIXTURE_OUTAGE_PLAN','')},check=True)
    finally:
        if 'capture_stop' in locals(): capture_stop.set()
        for s in servers:s.shutdown();s.server_close()
        for p in processes:
            p.terminate()
        for p in processes:
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        for log in logs:log.close()
        if private:private.dispose()
        with control.connect() as c:
            c.execute(text('DROP DATABASE IF EXISTS "'+name+'" WITH (FORCE)'))
            c.execute(text('DROP ROLE IF EXISTS "'+role+'"'))
        control.dispose()
        # Never upload runtime keys, passwords or raw application logs.
        import shutil
        shutil.rmtree(runtime)
if __name__=='__main__':main()
