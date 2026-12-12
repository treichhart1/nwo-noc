"""One private API workload process INSIDE the poller's existing CPU/memory cgroup.

No extra container/quota/polling thread/DB connection is granted. Spawn avoids
inheriting the monitoring engine, threads, locks or connection pool. Secrets use
private IPC, never argv, report fields or generic logs. Only offline fixtures.
"""
import multiprocessing
import os
import time
from pathlib import Path


def resource_proof():
    try:
        root=Path('/sys/fs/cgroup')
        return {'cpu_max':(root/'cpu.max').read_text().strip(),'memory_max':(root/'memory.max').read_text().strip(),
                'membership':Path('/proc/self/cgroup').read_text().strip(),'cgroup_inode':root.stat().st_ino}
    except OSError:return {'unavailable':True}


def controller_present(expected_pid):
    # A container's legitimate controller can be namespacePID1. Reparenting is
    # detected by identity change, never by treatingPID1 itself as disappearance.
    return type(expected_pid) is int and expected_pid>0 and os.getppid()==expected_pid


def _worker(pipe,round_marker):
    companion=None;engine=None
    try:
        message=pipe.recv()
        if not controller_present(message['parent_pid']):raise ValueError('Invalid controller process association')
        # Validate isolation again in the spawned interpreter before DB/network use.
        from app.core.config import settings
        if not(settings.offline_mode and settings.app_env=='staging' and settings.synthetic_monitoring_enabled):raise ValueError('Offline staging required')
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import NullPool
        from app.monitoring_companion import Companion
        engine=create_engine(message['url'],hide_parameters=True,poolclass=NullPool).execution_options(schema_translate_map={None:message['schema']})
        from app.core.database import Base
        Base.metadata.create_all(engine) # only the already-validated private benchmark schema
        companion=Companion(message['customers']);companion.round_marker=round_marker;companion.start(sessionmaker(engine),None)
        proof=resource_proof();pipe.send({'ready':True,'resources':proof,'pid':os.getpid()})
        while True:
            if not pipe.poll(1):
                if not controller_present(message['parent_pid']):raise RuntimeError('Controller disappeared')
                continue
            command=pipe.recv()
            if command['op']=='round':
                if 'mode' in command:companion.set_mode(command['mode'])
                companion.begin_round(command['number'],None)
                pipe.send({'round':command['number'],'at_ns':time.time_ns()})
            elif command['op']=='stop':
                report=companion.stop();companion=None
                report.update(round_correlation='nonblocking_shared_counter',parent_pid=message['parent_pid'],execution_layout='isolated_process_same_cgroup',resources=proof,final_resources=resource_proof(),process_pid=os.getpid())
                pipe.send({'report':report});break
            else:raise ValueError('Unknown fixture control operation')
        engine.dispose()
    except (EOFError,BrokenPipeError):pass
    except BaseException as error:
        try:pipe.send({'error':type(error).__name__})
        except (EOFError,BrokenPipeError):pass
    finally:
        try:
            if companion is not None:companion.stop()
        finally:
            if engine is not None:engine.dispose()
            pipe.close()


class IsolatedCompanion:
    def __init__(self,customers,*,schedule=None):
        if type(customers) is not int or customers not in (500,1000,2500):raise ValueError('Explicit synthetic capacity required')
        self.customers=customers;self.schedule=schedule;self.process=None;self.pipe=None;self.report=None;self.parent_resources=None;self.marker=None;self.last_mode='F'

    def receive(self,timeout):
        if not self.pipe.poll(timeout):raise TimeoutError('Bounded companion IPC timeout')
        try:message=self.pipe.recv()
        except EOFError:raise RuntimeError('Isolated workload disconnected; no implicit restart or retry') from None
        if 'error' in message:raise RuntimeError('Isolated companion failed: '+message['error'])
        return message

    def start(self,factory,base):
        from app.core.config import settings
        import re
        if not(settings.offline_mode and settings.app_env=='staging' and settings.synthetic_monitoring_enabled):raise ValueError('Isolated synthetic combined fixture required')
        bound=factory.kw['bind'];schema=bound.get_execution_options().get('schema_translate_map',{}).get(None)
        if not isinstance(schema,str) or not re.fullmatch(r'noc92_bench_[a-f0-9]{12}',schema):raise ValueError('Existing disposable benchmark schema required')
        self.parent_resources=resource_proof()
        context=multiprocessing.get_context('spawn');self.pipe,child=context.Pipe();self.marker=context.RawValue('q',0)
        self.process=context.Process(target=_worker,args=(child,self.marker),name='bounded-customer-api-workload',daemon=False)
        self.process.start();child.close()
        self.pipe.send({'parent_pid':os.getpid(),'url':bound.url.render_as_string(hide_password=False),'schema':schema,'customers':self.customers})
        ready=self.receive(120)
        if not ready.get('ready') or ready.get('resources')!=self.parent_resources:raise RuntimeError('Companion escaped the monitoring cgroup')

    def begin_round(self,number,at):
        if not self.process.is_alive():raise RuntimeError('Workload exited; no implicit retry')
        # Normal acceptance NEVER waits for API work before starting the timer.
        # One metadata integer, not telemetry/storage, is shared within the cgroup.
        self.marker.value=number
        if self.schedule and self.schedule[number-1]!=self.last_mode:
            mode=self.schedule[number-1]
            self.pipe.send({'op':'round','number':number,'mode':mode})
            if self.receive(15).get('round')!=number:raise RuntimeError('Diagnostic mode correlation mismatch')
            self.last_mode=mode

    def stop(self):
        if self.report is not None:return self.report
        if self.process is None:return {}
        try:
            if not self.process.is_alive():raise RuntimeError('Isolated workload exited before reconciliation')
            self.pipe.send({'op':'stop'});self.report=self.receive(35)['report']
            self.report['parent_resources']=self.parent_resources
            self.process.join(10)
            if self.process.is_alive() or self.process.exitcode!=0:raise RuntimeError('Isolated workload did not finish cleanly')
            if self.report['resources']!=self.parent_resources or self.report['final_resources']!=self.parent_resources:raise RuntimeError('Companion resource boundary changed')
            return self.report
        finally:
            if self.process.is_alive():self.process.terminate();self.process.join(5)
            self.pipe.close();self.process=None
