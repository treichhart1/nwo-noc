"""Actual PID-namespace lifecycle check, networkless and no database/credentials.

Run as Docker'sPID1 against the exact built backend before the long experiment.
This is functional regression evidence, never timing or release qualification.
"""
import json
import multiprocessing
import os
import time


def child(connection,expected):
    from app.monitoring_isolation import controller_present
    observed=[]
    for _ in range(3):
        observed.append({'parent_pid':os.getppid(),'controller_present':controller_present(expected)})
        time.sleep(1.05)
    connection.send(observed);connection.close()


def main():
    if os.getpid()!=1:raise ValueError('Actual containerPID1 required; no simulated acceptance')
    context=multiprocessing.get_context('spawn');parent,other=context.Pipe()
    worker=context.Process(target=child,args=(other,os.getpid()));started=time.monotonic();worker.start();other.close()
    try:
        if not parent.poll(8):raise RuntimeError('Bounded namespace regression timeout')
        rows=parent.recv();worker.join(2)
        if worker.is_alive() or worker.exitcode!=0 or len(rows)!=3 or any(r['parent_pid']!=1 or r['controller_present'] is not True for r in rows):raise RuntimeError('LivePID1 controller was rejected')
        print(json.dumps({'scope':'FunctionalPIDnamespace regression only; not performance qualification','parent_pid':os.getpid(),'observations':rows,'elapsed_seconds':round(time.monotonic()-started,3),'status':'PASS'}))
    finally:
        if worker.is_alive():worker.terminate();worker.join(2)
        parent.close()


if __name__=='__main__':main()
