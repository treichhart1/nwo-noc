"""Actual compiled UI + ASGI + isolated PostgreSQL + worker acceptance, synthetic only."""
import argparse, functools, http.client, http.server, json, os, secrets, subprocess, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from cryptography.fernet import Fernet

ROOT=Path(__file__).resolve().parents[2]

def main():
    p=argparse.ArgumentParser();p.add_argument('--isolated-synthetic',action='store_true',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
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
        from app.core.security import hash_password
        private=create_engine(target,hide_parameters=True)
        with Session(private) as db:
            db.add(User(username='admin',email='admin@example.invalid',password_hash=hash_password(env['ADMIN_PASSWORD']),role='admin'))
            services=[]
            for i in range(2):
                s=Site(name=['Synthetic Bowling Green POP','Synthetic Defiance POP'][i]);db.add(s);db.flush()
                d=Device(source='synthetic',external_id=f'support-radio-{i}',name=f'Synthetic subscriber radio {i}',ip_address=f'10.254.0.{i+1}',wisp_site_id=s.id,monitor_status='up',monitor_last_checked_at=now());db.add(d)
                c=CustomerAccount(external_id=f'SYNTHETIC-{i+1}',name='Synthetic support customer',phone=f'+1419555010{i}',email=f'support{i}@example.invalid',source_updated_at=now(),last_synced_at=now());db.add(c);db.flush()
                v=CustomerService(external_id=f'support-service-{i}',customer_id=c.id,status='active',service_type='wireless',mapping_state='verified',site_id=s.id,device_id=d.id,source_updated_at=now(),last_synced_at=now());db.add(v);db.flush();services.append(v.id)
                db.add(TelemetrySample(device_id=d.id,sampled_at=now(),latency_ms=12,packet_loss_percent=0,signal_dbm=-58,raw_data={}))
                if i:
                    inc=Incident(title='Synthetic confirmed backhaul outage',site_id=s.id);db.add(inc);db.flush()
                    state=OutageState(key=f'site:{s.id}',kind='site',target_id=s.id,site_id=s.id,first_seen=now(),last_seen=now(),state='down');db.add(state);db.flush()
                    db.add(OutageEpisode(key=state.key,incident_id=inc.id,status='active',classification='backhaul',confidence='confirmed',started_at=now(),confirmed_at=now(),evidence={'synthetic':True}))
                    db.add(IncidentCustomer(incident_id=inc.id,service_id=v.id,classification='affected',evidence={'synthetic':True},evaluated_at=now()))
            db.commit()
        from psycopg import sql
        with control.connect() as c:
            raw=c.connection.driver_connection
            raw.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(role),sql.Literal(password)))
        with private.begin() as c:
            c.execute(text('GRANT USAGE ON SCHEMA public TO "'+role+'"'))
            c.execute(text('GRANT SELECT,INSERT,UPDATE ON signup_public_budgets TO "'+role+'"'))
            for fn in ['noc_support_start(text,text,text,text)','noc_support_session(text)','noc_support_verify(text,text)','noc_support_message(text,text,text,text)','noc_support_submit(text,text,text,text,text)']:
                c.execute(text('GRANT EXECUTE ON FUNCTION public.'+fn+' TO "'+role+'"'))
        def launch(args,extra=None):
            log=open(runtime/f'process-{len(processes)}.log','w');logs.append(log)
            processes.append(subprocess.Popen([sys.executable,*args],cwd=ROOT/'backend',env={**env,**(extra or {})},stdout=log,stderr=log))
        launch(['-m','uvicorn','app.main:app','--host','127.0.0.1','--port','19083','--no-access-log'])
        public_url=target.set(username=role,password=password).render_as_string(hide_password=False)
        launch(['-m','uvicorn','app.signup.public_app:app','--host','127.0.0.1','--port','19082','--no-access-log'],{'DATABASE_URL':public_url})
        launch(['-m','app.customer_support.worker'])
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
            do_GET=route;do_POST=route;do_PATCH=route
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
        subprocess.run(['node',str(ROOT/'frontend/tests/support-acceptance.mjs')],cwd=ROOT/'frontend',env={**os.environ,'SUPPORT_PREVIEW_OUTPUT':str(a.output.resolve()),'SUPPORT_FIXTURE_PASSWORD':env['ADMIN_PASSWORD'],'SUPPORT_FIXTURE_SERVICES':json.dumps(services)},check=True)
    finally:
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
