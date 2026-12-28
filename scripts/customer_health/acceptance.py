"""Actual compiled Customer Health UI + ASGI + disposable PostgreSQL, synthetic only."""
import argparse
import functools
import http.client
import http.server
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from cryptography.fernet import Fernet

ROOT=Path(__file__).resolve().parents[2]


def prepare_output(output):
    output.mkdir(parents=True,exist_ok=False)
    runtime=output/'.private'
    runtime.mkdir(mode=0o700)
    return runtime


def finish_private(runtime,success):
    if success:
        shutil.rmtree(runtime)
    else:
        # Failed ASGI/browser diagnostics must survive; never publish runtime keys.
        (runtime/'key').unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--isolated-synthetic',action='store_true',required=True)
    parser.add_argument('--node-contract',action='store_true')
    parser.add_argument('--powercode-contract',action='store_true')
    parser.add_argument('--monitoring-contract',action='store_true')
    parser.add_argument('--all-modules',action='store_true',help='open every workspace and view over the monitoring fixture')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.monitoring_contract=args.monitoring_contract or args.all_modules
    if args.node_contract+args.powercode_contract+args.monitoring_contract>1:
        parser.error('Choose one independently seeded native contract per execution')
    base=make_url(os.environ['SUPPORT_INTEGRATION_DB_URL'])
    if base.host not in {'localhost','127.0.0.1'}:
        raise ValueError('Explicit loopback disposable PostgreSQL controller required')
    output=args.output.resolve();runtime=prepare_output(output)
    key=runtime/'key';key.write_bytes(Fernet.generate_key());key.chmod(0o600)
    name='healthgui_'+uuid4().hex
    target=base.set(database=name)
    control=create_engine(base,isolation_level='AUTOCOMMIT',hide_parameters=True)
    env={**os.environ,'DATABASE_URL':target.render_as_string(hide_password=False),'SECRET_KEY':secrets.token_urlsafe(40),'ADMIN_PASSWORD':secrets.token_urlsafe(32),'APP_ENV':'staging','OFFLINE_MODE':'true','LIBREQOS_ENABLED':'false','NOTIFICATIONS_VAULT_KEY_FILE':str(key),'SIGNUP_PII_KEY_FILE':str(key),'CUSTOMER_SUPPORT_ENABLED':'true'}
    if args.node_contract:env['LIBREQOS_ALLOWED_ORIGINS']='https://shaper.example.invalid,https://synthetic-node.example.invalid'
    if args.powercode_contract:
        env.update(CUSTOMER_PII_ENCRYPTION_ENABLED='true',POWERCODE_NATIVE_ENABLED='false',SYNTHETIC_MONITORING_ENABLED='true',SMS_CALLBACK_KEY_FILE=str(key))
    processes=[];servers=[];logs=[];private=None;success=False
    try:
        with control.connect() as db:
            db.execute(text('CREATE DATABASE "'+name+'"'))
        subprocess.run([sys.executable,'-m','alembic','upgrade','head'],cwd=ROOT/'backend',env=env,check=True)
        os.environ.update(env);sys.path.insert(0,str(ROOT/'backend'))
        from datetime import timedelta
        from sqlalchemy.orm import Session
        from app.models.entities import User,Site,Device,TelemetrySample,Incident,Sector
        from app.customers.models import CustomerAccount,CustomerService,IncidentCustomer
        from app.customer_health.models import HealthServer,HealthBinding,HealthSample,now
        from app.customer_health.libreqos import inventory,normalize
        from app.notifications.secrets import seal
        from app.down_detector.models import OutageState,OutageEpisode
        from app.customer_support.models import Ticket
        from app.signup import crypto
        from app.core.security import hash_password
        private=create_engine(target,hide_parameters=True)
        with Session(private) as db:
            admin=User(username='admin',email='admin@example.invalid',password_hash=hash_password(env['ADMIN_PASSWORD']),role='admin');db.add(admin);db.flush()
            for role in ('operator','technician'):
                db.add(User(username=role,email=role+'@example.invalid',password_hash=hash_password(env['ADMIN_PASSWORD']),role=role))
            at=now();sites=[];sectors=[]
            for label,lat,lon in [('Bowling Green',41.36,-83.65),('Defiance',41.28,-84.36),('Napoleon',41.39,-84.13),('Wauseon',41.55,-84.14)]:
                site=Site(name='Synthetic '+label+' POP',latitude=lat,longitude=lon);db.add(site);db.flush();sites.append(site)
                ap=Device(source='synthetic',external_id='health-ap-'+str(site.id),name='Synthetic '+label+' sector AP',ip_address='198.51.100.'+str(site.id),wisp_site_id=site.id,monitor_status='up',monitor_last_checked_at=at);db.add(ap);db.flush()
                sector=Sector(name='Synthetic '+label+' documented sector',site_id=site.id,device_id=ap.id);db.add(sector);db.flush();sectors.append(sector)
                db.add(TelemetrySample(device_id=ap.id,sampled_at=at,latency_ms=12,packet_loss_percent=0,signal_dbm=-58,raw_data={}))
            shaper=HealthServer(name='Synthetic west shaper',origin='https://shaper.example.invalid',credential=seal(str(key),'synthetic-token'),enabled=True,approved=True,status='connected',version='3.0.10',last_success_at=at,entitlement_note='Isolated fixture; no licensing approval');db.add(shaper);db.flush()
            service_ids=[];shared_incident_id=None
            for i in range(64):
                site=sites[i%4]
                device=Device(source='synthetic',external_id='health-radio-'+str(i),name='Synthetic subscriber radio '+str(i),ip_address='192.0.2.'+str(i+1),wisp_site_id=site.id,monitor_status='up',monitor_last_checked_at=at,parent_device_id=sectors[i%4].device_id);db.add(device)
                customer=CustomerAccount(external_id='SYN-HEALTH-'+str(i),name='Synthetic customer',email='synthetic'+str(i)+'@example.invalid',source_updated_at=at,last_synced_at=at);db.add(customer);db.flush()
                service=CustomerService(external_id='SYN-SERVICE-'+str(i),customer_id=customer.id,status='active',service_type='wireless',plan='Synthetic 100 / 20',mapping_state='verified',site_id=site.id,device_id=device.id,sector_id=sectors[i%4].id,source_updated_at=at,last_synced_at=at);db.add(service);db.flush();service_ids.append(service.id)
                db.add(TelemetrySample(device_id=device.id,sampled_at=at,latency_ms=12,packet_loss_percent=0,signal_dbm=-58,raw_data={}))
                circuit='circuit-'+str(i+1);digest=inventory([{'circuit_id':circuit,'device_id':'device-'+str(i+1)}],1000)[circuit]
                db.add(HealthBinding(server_id=shaper.id,circuit_id=circuit,service_id=service.id,approved_by=admin.id,inventory_digest=digest))
                for n in range(20):
                    row={'circuit_id':circuit,'plan_mbps':{'down':100,'up':20},'bytes_per_second':{'down':0 if i%11==0 else (12_000_000 if i%3==0 else 2_000_000)+(n%5)*10_000,'up':500_000},'rtt_current_p50_nanos':{'down':140_000_000 if i%3==0 else 14_000_000,'up':None},'tcp_retransmits':{'down':6 if i%3==0 else 0,'up':0},'tcp_packets':{'down':100,'up':10},'qoo':{'down':78.5,'up':None},'last_seen_nanos':2_000_000_000}
                    metrics=normalize([row],{circuit:digest},1000)[circuit]
                    observed=at-timedelta(seconds=(19-n)*300+(7200 if i==1 else 0))
                    db.add(HealthSample(server_id=shaper.id,circuit_id=circuit,observed_at=observed,inventory_digest=digest,metrics=metrics,evidence_kind='fixture'))
                if i==0:
                    ticket=Ticket(submission_key=str(uuid4()),digest='synthetic',reference='NWO-HEALTH-SYNTHETIC',customer_id=customer.id,service_id=service.id,status='open',priority='normal');crypto.initialize(ticket,{'notes':'Synthetic reviewed performance concern'});db.add(ticket)
                if i%4==0:
                    if shared_incident_id is None:
                        incident=Incident(title='Synthetic shared infrastructure outage',status='investigating',severity='high',site_id=site.id);db.add(incident);db.flush();shared_incident_id=incident.id
                        state=OutageState(key='health-site-'+str(site.id),kind='site',target_id=site.id,site_id=site.id,first_seen=at,last_seen=at,state='down');db.add(state);db.flush()
                        db.add(OutageEpisode(key=state.key,incident_id=incident.id,started_at=at,confirmed_at=at,status='active',classification='backhaul',confidence='confirmed',evidence={'synthetic':True}))
                    db.add(IncidentCustomer(incident_id=shared_incident_id,service_id=service.id,classification='confirmed',evidence={'synthetic':True},evaluated_at=at))
            if args.node_contract:
                import httpx
                sys.path.insert(0,str(ROOT/'backend/tests'))
                from test_libreqos_node import fixture as node_fixture,transport as node_transport
                from app.customer_health import node_api
                from app.customer_health.models import HealthServerSample
                for num in range(2):
                    data=node_fixture(120 if num==0 else 2)
                    if num==1:data['/all_circuits_combined'][1]['rtt_current_p50_nanos']={'down':None,'up':None}
                    result=node_api.snapshot('https://synthetic-node.example.invalid',['https://synthetic-node.example.invalid'],'synthetic-token',1000,transport=node_transport(data))
                    node=HealthServer(name='Synthetic installed-node '+str(num+1),origin='https://synthetic-node.example.invalid',credential=seal(str(key),'synthetic-token'),enabled=True,approved=True,status='connected',version=node_api.VERSION,contract_profile=node_api.PROFILE,retention_days=365,last_success_at=at,entitlement_note='Synthetic contract fixture; no live or post-trial acceptance',queue_totals=result['global_queues']|{'inventory':result['identities']})
                    db.add(node);db.flush()
                    for cid,metrics in result['metrics'].items():
                        for age in [0,1,7,31,90]:
                            db.add(HealthSample(server_id=node.id,circuit_id=cid,observed_at=at-timedelta(days=age),inventory_digest=result['identities'][cid],metrics=metrics,evidence_kind='fixture'))
                    for age in [0,1,7,31,90]:db.add(HealthServerSample(server_id=node.id,observed_at=at-timedelta(days=age),metrics=result['global_queues'],evidence_kind='fixture'))
            if args.monitoring_contract:
                sys.path[:0]=[str(ROOT/'backend/tests'),str(ROOT/'scripts/customer_health')]
                from monitoring_fixture import seed
                (output/'monitoring-fixture.json').write_text(json.dumps(seed(db,sites,at)|{'synthetic_only':True}))
            if args.powercode_contract:
                from app.customers.powercode_models import PowercodeConnection,PowercodeObservation
                from app.customers import powercode_native
                from app.customers.powercode_native_api import review,Review
                from app.notifications.models import NotificationCredential
                from tests.powercode_native_fixtures import inventory as source_inventory
                from sqlalchemy import select
                # Existing baseline customers are a distinct synthetic source.
                for index,customer in enumerate(db.scalars(select(CustomerAccount).order_by(CustomerAccount.id))):
                    customer.email='baseline-health-'+str(index)+'@example.invalid'
                connection=PowercodeConnection(id=1,endpoint='https://powercode.synthetic.invalid:444',allowed_origin='https://powercode.synthetic.invalid:444',
                    auth_method='powercode_v2_key_only',source_key=str(uuid4()),emergency_disabled=True,updated_by=admin.id,
                    native_options={'address':'10.254.0.2','server_timezone':'UTC','configured_unit':'kbps','maxin_direction':'download',
                        'advertised_unit':'unreviewed','reviewed_billing_status':{'Active':'active'}})
                db.add(connection);db.flush()
                source=source_inventory()
                powercode_native.apply_candidate(db,connection,source,source['tickets'],evidence_kind='fixture')
                db.flush()
                first=db.get(PowercodeObservation,(connection.source_key,'assignment','1'))
                radio=db.scalar(select(Device).where(Device.external_id=='health-radio-0'))
                review(db,admin,Review(kind='assignment',external_id='1',digest=first.digest,device_id=radio.id,site_id=radio.wisp_site_id))
                db.add(HealthBinding(server_id=shaper.id,circuit_id='powercode-synthetic-circuit',service_id=first.service_id,approved_by=admin.id,inventory_digest='c'*64))
                db.add(HealthSample(server_id=shaper.id,circuit_id='powercode-synthetic-circuit',inventory_digest='c'*64,
                    metrics={'configured_mbps':{'down':100,'up':20},'throughput_mbps':{'down':0,'up':0},'rtt_p50_ms':{'down':15,'up':None}},evidence_kind='fixture'))
                db.add(NotificationCredential(provider='powercode',ciphertext=seal(str(key),'synthetic-powercode-key-not-for-publication')))
                (output/'powercode-fixture.json').write_text(json.dumps({'service_id':first.service_id,'device_id':radio.id,'site_id':radio.wisp_site_id,'synthetic_only':True}))
            db.commit()
        log=(runtime/'application.log').open('w');logs.append(log)
        processes.append(subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','19183'],cwd=ROOT/'backend',env=env,stdout=log,stderr=subprocess.STDOUT))
        class Proxy(http.server.SimpleHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def route(self):
                if self.path.startswith('/api/'):
                    size=int(self.headers.get('Content-Length','0'))
                    if size>32000:
                        self.send_error(413);return
                    conn=http.client.HTTPConnection('127.0.0.1',19183,timeout=15)
                    headers={k:v for k,v in self.headers.items() if k.lower() not in {'host','connection'}}
                    conn.request(self.command,self.path,self.rfile.read(size) if size else None,headers)
                    response=conn.getresponse();data=response.read();self.send_response(response.status)
                    for k,v in response.getheaders():
                        if k.lower() not in {'content-length','connection','transfer-encoding'}:
                            self.send_header(k,v)
                    self.send_header('Content-Length',str(len(data)))
                    try:
                        self.end_headers();self.wfile.write(data)
                    except (BrokenPipeError,ConnectionResetError):
                        # Browser navigation may cancel an in-flight response.
                        # Release the real backend connection; do not fabricate
                        # a response or hide application/HTTP failures.
                        pass
                    finally:
                        conn.close()
                    return
                if self.command!='GET':
                    self.send_error(405);return
                super().do_GET()
            do_GET=route;do_POST=route;do_PUT=route
        # Parallel browsers overflow the default queue of 5; the kernel then delays their requests by a second or more.
        http.server.ThreadingHTTPServer.request_queue_size=128
        server=http.server.ThreadingHTTPServer(('127.0.0.1',19181),functools.partial(Proxy,directory=str(ROOT/'frontend/dist')));servers.append(server);threading.Thread(target=server.serve_forever,daemon=True).start()
        for _ in range(100):
            try:
                conn=http.client.HTTPConnection('127.0.0.1',19183,timeout=1);conn.request('GET','/health');response=conn.getresponse();response.read();conn.close()
                if response.status==200:
                    break
            except OSError:
                pass
            time.sleep(.2)
        else:
            raise RuntimeError('Actual synthetic ASGI startup failed')
        browser_script='frontend/tests/all-modules-acceptance.mjs' if args.all_modules else 'frontend/tests/monitoring-acceptance.mjs' if args.monitoring_contract else 'frontend/tests/powercode-acceptance.mjs' if args.powercode_contract else ('frontend/tests/libreqos-acceptance.mjs' if args.node_contract else 'frontend/tests/health01-acceptance.mjs')
        subprocess.run(['node',str(ROOT/browser_script)],cwd=ROOT/'frontend',env={**env,'HEALTH_PREVIEW_OUTPUT':str(output)},check=True)
        (output/'fixture-manifest.json').write_text(json.dumps({'synthetic_only':True,'services':493 if args.powercode_contract else 64,'sites':4,'powercode_contract_fixture':args.powercode_contract,'monitoring_contract_fixture':args.monitoring_contract,'history_samples':1281 if args.powercode_contract else (1890 if args.node_contract else 1280),'native_contract_fixture':args.node_contract,'additional_server_history_samples':10 if args.node_contract else 0,'native_providers_enabled':False,'database':'disposable PostgreSQL','source_revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'source_worktree_dirty':bool(subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip())},indent=2))
        success=True
    finally:
        for server in servers:
            server.shutdown();server.server_close()
        for process in processes:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill();process.wait()
        for log in logs:
            log.close()
        if private:
            private.dispose()
        with control.connect() as db:
            db.execute(text('DROP DATABASE IF EXISTS "'+name+'" WITH (FORCE)'))
        if args.powercode_contract and (runtime/'application.log').exists():
            shutil.copyfile(runtime/'application.log',output/'application.log')
        control.dispose();finish_private(runtime,success)


if __name__=='__main__':
    main()
