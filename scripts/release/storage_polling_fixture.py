"""Isolated six-round storage diagnostic using the ORIGINAL mature poller.

Mounted outside the immutable application package. Not an acceptance entrypoint.
Only timing wrappers change; transaction/collection/history behavior is original.
"""
import json
import os
import threading
import signal
import time
from datetime import datetime, timezone
from contextlib import ExitStack
from unittest.mock import patch
from sqlalchemy.orm import Session
from app.monitoring_benchmark import measure


def main():
    if os.environ.get('NOC_STORAGE_DIAGNOSTIC_PROFILE') not in {'A','B','C','D'}:
        raise ValueError('Explicit separate storage diagnostic required')
    progress=None
    hooks=ExitStack()
    if os.environ.get('NOC_STORAGE_PROGRESS')=='1':
        from runner_runtime import Progress
        progress=Progress();progress.start()
        # External diagnostic wrappers only: immutable image/application unchanged.
        # Reset occurs before the original timed interval; snapshot follows it.
        from app import monitoring_benchmark as benchmark
        from app import monitoring_seed, monitoring_backfill
        state={'round':0,'integrity_pending':False,'final':False}
        def phase(phase_name, fn):
            def wrapped(*args,**kwargs):
                progress.enter(phase_name)
                result=fn(*args,**kwargs)
                progress.complete(phase_name)
                if phase_name=='migrations_metadata':progress.enter('fixture_inventory')
                return result
            return wrapped
        hooks.enter_context(patch.object(benchmark.Base.metadata,'create_all',phase('migrations_metadata',benchmark.Base.metadata.create_all)))
        hooks.enter_context(patch.object(monitoring_seed,'seed',phase('historical_seeding',monitoring_seed.seed)))
        hooks.enter_context(patch.object(monitoring_backfill,'batch',phase('historical_projection_backfill',monitoring_backfill.batch)))
        reset=benchmark.PollProfile.reset
        def round_start(*args,**kwargs):
            if state['integrity_pending']:
                progress.complete('integrity_verification',round_number=state['round'])
            state['round']+=1;state['integrity_pending']=False
            progress.enter('monitoring_round',round_number=state['round'])
            return reset(*args,**kwargs)
        hooks.enter_context(patch.object(benchmark.PollProfile,'reset',round_start))
        snapshot=benchmark.RuntimeDiagnostics.snapshot
        def integrity(*args,**kwargs):
            # Original timing has stopped before diagnostics.snapshot is called.
            progress.complete('monitoring_round')
            progress.enter('integrity_verification',round_number=state['round'])
            state['integrity_pending']=True
            return snapshot(*args,**kwargs)
        hooks.enter_context(patch.object(benchmark.RuntimeDiagnostics,'snapshot',integrity))
        health=benchmark.health
        def final_integrity(*args,**kwargs):
            if state['integrity_pending']:
                progress.complete('integrity_verification',round_number=state['round'])
                state['integrity_pending']=False
            state['final']=True
            return phase('final_integrity_verification',health)(*args,**kwargs)
        hooks.enter_context(patch.object(benchmark,'health',final_integrity))
        create_engine=benchmark.create_engine
        def engine_with_progress(*args,**kwargs):
            engine=create_engine(*args,**kwargs)
            begin=engine.begin;dispose=engine.dispose
            def beginning(*a,**kw):
                if state['final']:progress.enter('cleanup')
                return begin(*a,**kw)
            def disposing(*a,**kw):
                result=dispose(*a,**kw)
                if state['final']:progress.complete('cleanup')
                return result
            engine.begin=beginning;engine.dispose=disposing
            return engine
        hooks.enter_context(patch.object(benchmark,'create_engine',engine_with_progress))
        progress.enter('database_initialization')
    events=[]
    overflow=[]
    original_fsync=os.fsync
    original_commit=Session.commit
    customers=os.environ.get('NOC_STORAGE_COMBINED_CUSTOMERS')
    if customers is not None and customers not in {'500','1000','2500'}:
        raise ValueError('Explicit supported synthetic customer profile required')
    capacity=300000 if customers else 50000
    original_term=signal.getsignal(signal.SIGTERM)
    def interrupted(signum,frame):
        raise SystemExit('Isolated diagnostic interrupted; partial events retained')
    signal.signal(signal.SIGTERM,interrupted)

    def wrap(operation,fn):
        def measured(*args,**kwargs):
            started=time.monotonic_ns()
            utc=datetime.now(timezone.utc).isoformat()
            outcome='success'
            try:
                return fn(*args,**kwargs)
            except BaseException:
                outcome='exception'
                raise
            finally:
                if len(events)<capacity:
                    events.append({'operation':operation,'started_at':utc,
                        'completed_at':datetime.now(timezone.utc).isoformat(),
                        'monotonic_ns':started,'duration_ns':time.monotonic_ns()-started,
                        'thread':threading.get_ident(),'outcome':outcome})
                elif not overflow:
                    overflow.append(True)
        return measured

    def begin():
        # Original PollProfile wrappers are already installed. Do not replace
        # their counters or change any transaction/savepoint/durability boundary.
        os.fsync=wrap('filesystem.fsync',os.fsync)
        Session.commit=wrap('transaction.commit',Session.commit)

    try:
        if customers:
            from app.monitoring_isolation import IsolatedCompanion
            companion=IsolatedCompanion(int(customers))
            original_round=companion.begin_round
            def begin_round(number,at):
                if number==1:begin()
                return original_round(number,at)
            companion.begin_round=begin_round
            row=measure(1000,sustained=True,mature_history=1000,combined_observer=companion)
        else:
            row=measure(1000,mature_history=1000,before_measurement=begin)
        row['storage_transaction_events']={'events':events,'overflow':bool(overflow),
            'scope':'Bounded in-memory UTC/monotonic events. No SQL, parameters, payloads or credentials. Inclusive concurrent durations must not be summed as wall time.'}
        if progress:progress.enter('evidence_serialization')
        if progress:progress.write(row)
        else:print(json.dumps(row),flush=True)
        if progress:progress.complete('evidence_serialization')
        if overflow:raise RuntimeError('Storage timing events incomplete; all retained events preserved')
    except BaseException as error:
        incomplete={'storage_incomplete':True,'failure_type':type(error).__name__,
                    'storage_transaction_events':{'events':events,'overflow':bool(overflow)}}
        if progress:progress.write(incomplete)
        else:print(json.dumps(incomplete),flush=True)
        raise
    finally:
        # The benchmark restores its own wrappers first; restore actual originals.
        os.fsync=original_fsync
        Session.commit=original_commit
        signal.signal(signal.SIGTERM,original_term)
        hooks.close()
        if progress:progress.close()


if __name__=='__main__':
    main()
