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
from sqlalchemy.orm import Session
from app.monitoring_benchmark import measure


def main():
    if os.environ.get('NOC_STORAGE_DIAGNOSTIC_PROFILE') not in {'A','B','C','D'}:
        raise ValueError('Explicit separate storage diagnostic required')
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
        print(json.dumps(row),flush=True)
        if overflow:raise RuntimeError('Storage timing events incomplete; all retained events preserved')
    except BaseException as error:
        print(json.dumps({'storage_incomplete':True,'failure_type':type(error).__name__,
                          'storage_transaction_events':{'events':events,'overflow':bool(overflow)}}),flush=True)
        raise
    finally:
        # The benchmark restores its own wrappers first; restore actual originals.
        os.fsync=original_fsync
        Session.commit=original_commit
        signal.signal(signal.SIGTERM,original_term)


if __name__=='__main__':
    main()
