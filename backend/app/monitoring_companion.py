"""Explicit synthetic combined workload; never a provider or production worker.

One bounded companion thread and one independent DB connection share the SAME
backend resource limit and benchmark schema. Original polling pool/workload stays
unchanged. No extra monitoring devices, samples, jobs or receipts are inserted.
"""
import argparse
import asyncio
import json
import secrets
import tempfile
import threading
import time
import gc
import resource
from datetime import datetime, timezone
from datetime import timedelta
from pathlib import Path
from uuid import uuid4
import httpx
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, select, event, func
from sqlalchemy.orm import sessionmaker, Session
from app.core.config import settings
from app.models.entities import Device, User, Incident
from app.customers.models import CustomerAccount, CustomerService, IncidentCustomer
from app.customer_health.models import HealthServer, HealthBinding, now
from app.customer_health.libreqos import inventory, PATHS
from app.customer_health import service
from app.notifications.secrets import seal
from app.customer_support import diagnostics, engine
from app.customer_support.guidance import reply
from app.customer_support.contracts import Message
from app.customer_support.models import Conversation, Ticket
from app.down_detector.models import OutageState, OutageEpisode
from app.signup import crypto


class Companion:
    def __init__(self, customers):
        if customers not in (500,1000,2500):raise ValueError('Explicit synthetic capacity required')
        self.customers=customers;self.finished=threading.Event();self.thread=None
        self.mode="F";self.round_id=None;self.cycle_lock=threading.Lock();self.gc_events={};self.gc_starts={};self.request_cpu=0.;self.serialization_cpu=0.;self.serialization_wall=0.;self.sql_seconds=0.;self.commits=0;self.commit_seconds=0.;self.commit_starts={};self.records=[];self.requests=[];self.errors=[];self.saved={};self.database=None;self.root=None;self.app=None;self.previous_override=None;self.authentications=0

    def set_mode(self, mode):
        if mode not in 'ABCDEF' or len(mode)!=1:raise ValueError('Unknown matched component')
        with self.cycle_lock:self.mode=mode

    def begin_round(self, number, at):
        self.round_id=number

    def gc_event(self, phase, info):
        g=str(info['generation'])
        if phase=='start':self.gc_starts[g]=time.perf_counter()
        elif g in self.gc_starts:
            elapsed=time.perf_counter()-self.gc_starts.pop(g)
            r=self.gc_events.setdefault(g,{'collections':0,'seconds':0.,'max_seconds':0.})
            r['collections']+=1;r['seconds']+=elapsed;r['max_seconds']=max(r['max_seconds'],elapsed)

    def start(self, factory, base):
        if not (settings.offline_mode and settings.app_env=='staging' and settings.synthetic_monitoring_enabled):
            raise ValueError('Isolated synthetic combined fixture required')
        bound=factory.kw['bind'];schema=bound.get_execution_options().get('schema_translate_map',{}).get(None)
        import re
        if not isinstance(schema,str) or not re.fullmatch(r'noc92_bench_[a-f0-9]{12}',schema):
            raise ValueError('Existing disposable benchmark schema required')
        self.database=create_engine(bound.url,pool_size=1,max_overflow=0,pool_timeout=2,hide_parameters=True,
            connect_args={'connect_timeout':3,'options':'-c statement_timeout=5000 -c lock_timeout=1000'}).execution_options(schema_translate_map={None:schema})
        class WorkloadSession(Session):pass
        self.factory=sessionmaker(self.database,class_=WorkloadSession,expire_on_commit=False)
        def before_commit(db):self.commit_starts[id(db)]=time.perf_counter()
        def after_commit(db):
            start=self.commit_starts.pop(id(db),None)
            if start is not None:self.commits+=1;self.commit_seconds+=time.perf_counter()-start
        event.listen(WorkloadSession,'before_commit',before_commit);event.listen(WorkloadSession,'after_commit',after_commit)
        self.root=tempfile.TemporaryDirectory(prefix='combined-fixture-')
        key=Path(self.root.name)/'key';key.write_bytes(Fernet.generate_key());key.chmod(0o600)
        changes={'signup_pii_key_file':str(key),'notifications_vault_key_file':str(key),
            'libreqos_enabled':True,'integrations_admin_approved':True,'libreqos_allowed_origins':'https://shaper.example.invalid'}
        for k,v in changes.items():self.saved[k]=getattr(settings,k);setattr(settings,k,v)
        at=now()
        from app.core.security import hash_password
        self.login={'username':'combined-fixture','password':secrets.token_urlsafe(24)}
        with self.factory.begin() as db:
            devices=list(db.scalars(select(Device).order_by(Device.id)))
            if len(devices) not in (500,1000) or len({d.wisp_site_id for d in devices})!=40 or any(d.source!='synthetic' for d in devices):
                raise ValueError('Designated500or1000device/40POP synthetic workload required')
            actor=User(username='combined-fixture',email='combined@example.invalid',password_hash=hash_password(self.login['password']),role='admin');db.add(actor);db.flush()
            accounts=[CustomerAccount(external_id='combined-'+str(i),name='Synthetic combined account',source_updated_at=at,last_synced_at=at) for i in range(self.customers)]
            db.add_all(accounts);db.flush()
            services=[CustomerService(external_id='combined-service-'+str(i),customer_id=a.id,status='active',service_type='wireless',mapping_state='verified',site_id=devices[i%len(devices)].wisp_site_id,device_id=devices[i%len(devices)].id,source_updated_at=at,last_synced_at=at) for i,a in enumerate(accounts)]
            db.add_all(services);db.flush()
            server=HealthServer(name='Synthetic combined shaper',origin='https://shaper.example.invalid',credential=seal(str(key),'synthetic-token'),enabled=True,approved=True,reviewed_circuit_cap=self.customers,entitlement_note='Synthetic fixtures; real entitlement NOT TESTED');db.add(server);db.flush();self.server=server.id
            rows=[{'circuit_id':'circuit-'+str(i),'device_id':'device-'+str(i)} for i in range(self.customers)]
            digests=inventory(rows,self.customers)
            db.add_all([HealthBinding(server_id=server.id,circuit_id='circuit-'+str(i),service_id=s.id,approved_by=actor.id,inventory_digest=digests['circuit-'+str(i)]) for i,s in enumerate(services)])
            incident=Incident(title='Synthetic combined shared outage',site_id=devices[0].wisp_site_id);db.add(incident);db.flush()
            state=OutageState(key='combined-shared',kind='site',target_id=devices[0].wisp_site_id,site_id=devices[0].wisp_site_id,first_seen=at,last_seen=at,state='down');db.add(state);db.flush()
            db.add(OutageEpisode(key=state.key,incident_id=incident.id,started_at=at,confirmed_at=at,status='active',classification='synthetic',confidence='confirmed',evidence={'synthetic':True}))
            affected=[s for s in services if s.site_id==devices[0].wisp_site_id]
            db.add_all([IncidentCustomer(incident_id=incident.id,service_id=s.id,classification='confirmed',evaluated_at=at,evidence={'synthetic':True}) for s in affected]);self.incident=incident.id
            conversation=Conversation(id=str(uuid4()),token_hash=crypto.digest('support_session',uuid4().hex),expires_at=at+timedelta(hours=2),customer_id=accounts[0].id,service_id=services[0].id,verified_at=at)
            crypto.initialize(conversation,{'history':[]});db.add(conversation);db.flush();self.conversation=conversation.id
            self.payload={'/api/v3/version':{'schema_version':1,'libreqos':{'source_version':'3.0.10'},'lqos_api':{'version':'0.2.0'}},
                '/api/v3/shaped_devices':rows,
                '/api/v3/all_circuits_combined':[{'circuit_id':'circuit-'+str(i),'plan_mbps':{'down':100,'up':20},'bytes_per_second':{'down':12_000_000 if i%4==0 else 1_000_000,'up':100_000},'rtt_current_p50_nanos':{'down':140_000_000 if i%4==0 else 10_000_000,'up':None},'tcp_packets':{'down':100,'up':10},'tcp_retransmits':{'down':6 if i%4==0 else 0,'up':0},'qoo':{'down':78,'up':None},'last_seen_nanos':1_000_000_000} for i in range(self.customers)],
                '/api/v3/queue_stats_total':{'drops':{'down':3,'up':0},'marks':{'down':9,'up':0}}}
        from app.main import app
        from app.core.database import get_db
        self.app=app;self.dependency=get_db
        self.had_override=get_db in app.dependency_overrides
        self.previous_override=app.dependency_overrides.get(get_db)
        def sessions():
            ident=threading.get_ident();start=time.thread_time()
            try:
                with self.factory() as db:yield db
            finally:
                if threading.get_ident()==ident:self.request_cpu+=time.thread_time()-start
        app.dependency_overrides[get_db]=sessions
        self.authorization={};self.next_authentication=0;self.authentications=0
        self.selects=0
        def count(conn,cursor,sql,*args):
            if sql.lstrip().upper().startswith('SELECT'):self.selects+=1
        event.listen(self.database,'before_cursor_execute',count)
        def sql_start(conn,cursor,sql,params,context,executemany):context._fixture_at=time.perf_counter()
        def sql_end(conn,cursor,sql,params,context,executemany):self.sql_seconds+=time.perf_counter()-context._fixture_at
        event.listen(self.database,'before_cursor_execute',sql_start);event.listen(self.database,'after_cursor_execute',sql_end)
        from starlette.responses import JSONResponse
        self.render_original=JSONResponse.render
        def render(instance,content):
            cpu=time.thread_time();started=time.perf_counter()
            try:return self.render_original(instance,content)
            finally:self.serialization_cpu+=time.thread_time()-cpu;self.serialization_wall+=time.perf_counter()-started
        self.render_wrapper=render;JSONResponse.render=render
        def transport(request):
            if request.method!='GET' or request.url.path not in PATHS or request.headers.get('x-bearer')!='synthetic-token':raise ValueError('Unapproved fixture request')
            self.requests.append(request.url.path);return httpx.Response(200,json=self.payload[request.url.path])
        self.transport=httpx.MockTransport(transport)
        gc.callbacks.append(self.gc_event)
        self.cycle() # fail before measurement if setup is incomplete
        self.thread=threading.Thread(target=self.run,name='bounded-combined-fixture',daemon=False);self.thread.start()

    async def dashboard(self):
        import anyio
        anyio.to_thread.current_default_thread_limiter().total_tokens=1
        transport=httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport,base_url='http://127.0.0.1',timeout=10) as client:
            if time.monotonic()>=self.next_authentication:
                response=await asyncio.wait_for(client.post('/api/auth/login',data=self.login),timeout=10)
                if response.status_code!=200:raise ValueError('Synthetic operator authentication failed')
                self.authorization={'Authorization':'Bearer '+response.json()['access_token']}
                self.next_authentication=time.monotonic()+settings.access_token_expire_minutes*30
                self.authentications+=1
            started=time.perf_counter()
            summary=await asyncio.wait_for(client.get('/api/customer-health/summary',headers=self.authorization),timeout=10)
            page=await asyncio.wait_for(client.get('/api/customer-health?limit=50',headers=self.authorization),timeout=10)
            if summary.status_code!=200 or page.status_code!=200:raise ValueError('Authenticated customer health HTTP contract failed')
            return summary.json(),page.json()['items'],time.perf_counter()-started

    def cycle(self):
        with self.cycle_lock:return self._cycle()

    def _cycle(self):
        mode=self.mode;round_id=self.round_marker.value if hasattr(self,'round_marker') else self.round_id
        if mode=='A':return
        at=now();started=time.perf_counter();cpu=time.process_time();thread_cpu=time.thread_time();queries=self.selects
        gc_before=sum(r['seconds'] for r in tuple(self.gc_events.values()))
        metrics_before=(self.request_cpu,self.serialization_cpu,self.serialization_wall,self.sql_seconds,self.commit_seconds,self.commits)
        sql_started=time.perf_counter();collected=0
        with self.factory.begin() as db:
            server=db.get(HealthServer,self.server)
            if mode in 'DF' and (server.last_attempt_at is None or (at-server.last_attempt_at).total_seconds()>=300):
                result=service.poll(db,self.server,transport=self.transport,at=at)
                if result.get('samples')!=self.customers:raise ValueError('Incomplete bulk fixture collection')
                collected=result['samples']
            from sqlalchemy import update
            db.execute(update(IncidentCustomer).where(IncidentCustomer.incident_id==self.incident).values(evaluated_at=at))
        collection_seconds=time.perf_counter()-sql_started
        http_seconds=direct_seconds=support_seconds=0.;summary={};page=[]
        if mode in 'EF':
            summary,page,http_seconds=asyncio.run(self.dashboard())
        elif mode=='C':
            t=time.perf_counter()
            with self.factory() as db:
                summary=service.summary(db);page=service.fleet(db,limit=50)
            direct_seconds=time.perf_counter()-t
        if mode in 'CEF' and (summary['active_services']!=self.customers or summary['active_customers']!=self.customers or len(page)!=50):
            raise ValueError('Canonical reconciliation failed')
        if mode in 'BF':
            with self.factory.begin() as db:
                c=db.get(Conversation,self.conversation)
                safe,private=diagnostics.collect(db,c.customer_id,c.service_id,at=now())
                message=Message(request_key=uuid4(),topic='No internet',text='Synthetic confirmed assistance request',confirm_ticket=True)
                support_started=time.perf_counter();answer=reply(message,safe)
                reference=engine.ticket(db,c,message,safe,private)
                if not reference or not answer.get('text') or db.scalar(select(func.count()).select_from(Ticket))!=1:raise ValueError('Canonical ticket was not safely reused')
                support_seconds=time.perf_counter()-support_started
        self.records.append({'at':at.isoformat(),'completed_at':now().isoformat(),'round_id':round_id,'mode':mode,
            'elapsed_seconds':time.perf_counter()-started,'process_cpu_seconds':time.process_time()-cpu,'driver_thread_cpu_seconds':time.thread_time()-thread_cpu,
            'request_worker_cpu_seconds':self.request_cpu-metrics_before[0],'serialization_cpu_seconds':self.serialization_cpu-metrics_before[1],'serialization_wall_seconds':self.serialization_wall-metrics_before[2],
            'sql_execution_seconds':self.sql_seconds-metrics_before[3],'flush_commit_seconds':self.commit_seconds-metrics_before[4],'commit_events':self.commits-metrics_before[5],
            'gc_seconds':sum(r['seconds'] for r in tuple(self.gc_events.values()))-gc_before,'collection_seconds':collection_seconds,'collected_circuits':collected,
            'dashboard_http_seconds':http_seconds,'direct_health_seconds':direct_seconds,'support_seconds':support_seconds,
            'selects':self.selects-queries,'summary':summary,'page_services':len(page),'fixture_http_requests':len(self.requests),'canonical_tickets':1 if mode in 'BF' else None})

    def run(self):
        while not self.finished.wait(10):
            try:self.cycle()
            except Exception as error:
                self.errors.append(type(error).__name__);self.finished.set()

    def stop(self):
        self.finished.set()
        if self.thread is not None:self.thread.join(timeout=30)
        try:
            if self.thread is not None and self.thread.is_alive():raise ValueError('Combined fixture failed to stop')
            return {'customer_mappings':self.customers,'scope':'Actual authenticated private ASGI dashboard routes, shared-schema bulk shaper fixtures and canonical deterministic support/ticket processing; no live providers or AI server; not public abuse-load certification',
                'execution_layout':'inline','gc':self.gc_events,'process_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'process_cpu_seconds':time.process_time(),'successful_authentications':self.authentications,'worker_threads':1,'dashboard_http_concurrency':1,'database_pool_size':1,'pool_checked_out_at_stop':self.database.pool.checkedout() if self.database is not None else 0,'same_backend_resource_limit':True,'collection_interval_seconds':300,'request_interval_seconds':10,'cycles':self.records,'fixture_http_requests':len(self.requests),'errors':self.errors}
        finally:
            if self.gc_event in gc.callbacks:gc.callbacks.remove(self.gc_event)
            if hasattr(self,'render_wrapper'):
                from starlette.responses import JSONResponse
                if JSONResponse.render is self.render_wrapper:JSONResponse.render=self.render_original
            if self.app is not None:
                if self.had_override:self.app.dependency_overrides[self.dependency]=self.previous_override
                else:self.app.dependency_overrides.pop(self.dependency,None)
                self.app=None
            if self.database is not None:self.database.dispose()
            for k,v in self.saved.items():setattr(settings,k,v)
            self.saved={}
            if hasattr(self,'login'):self.login.clear()
            if hasattr(self,'authorization'):self.authorization.clear()
            if self.root is not None:self.root.cleanup()

