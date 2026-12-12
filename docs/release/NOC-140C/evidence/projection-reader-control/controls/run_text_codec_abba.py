"""Fixed predetermined A-B-B-A control; no favorable rerun or acceptance claim."""
import json,os,subprocess,time,statistics
from pathlib import Path
b=Path('/workspace/noc140c-evidence');start=time.monotonic()
while not (b/'CODEC-FULL-ABBA.json').exists():
 if time.monotonic()-start>1800:raise RuntimeError('Previous fixedcontrol didnotfinish;inspectlogs')
 time.sleep(5)
# This next experiment also has a predetermined A-B-B-A order.
for trial,label in [('1','baseline')]:
 env=os.environ.copy();env['PYTHONPATH']='/workspace/nwo-140c/backend'
 with (b/f'text-codec-full-{trial}.log').open('w') as log:
  subprocess.run(['/workspace/health01-venv/bin/python',str(b/'text_projection_full_control.py'),label,trial],env=env,cwd='/workspace/nwo-140c',stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True)
start=time.monotonic()
while not (b/'TEXT-CODEC-FULL-1-baseline.json').exists():
 if time.monotonic()-start>900:raise RuntimeError('Baseline1 didnotproducecompleteevidence;inspectcodec-full-1.log')
 time.sleep(5)
for trial,label in [('2','candidate'),('3','candidate'),('4','baseline')]:
 env=os.environ.copy();env['PYTHONPATH']='/workspace/nwo-140c/backend'
 with (b/f'text-codec-full-{trial}.log').open('w') as log:
  subprocess.run(['/workspace/health01-venv/bin/python',str(b/'text_projection_full_control.py'),label,trial],env=env,cwd='/workspace/nwo-140c',stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True)
 print(json.dumps({'completed':trial,'label':label}),flush=True)
rows=[]
for trial,label in [('1','baseline'),('2','candidate'),('3','candidate'),('4','baseline')]:
 d=json.loads((b/f'TEXT-CODEC-FULL-{trial}-{label}.json').read_text());rs=d['result']['rounds'];rows.append({'trial':trial,'label':label,'wall_seconds':[r['elapsed_seconds'] for r in rs],'cpu_seconds':[r['resources']['cpu_seconds'] for r in rs],'select_counts':[r['sql_statements']['SELECT'] for r in rs],'samples_and_unique_receipts':d['result']['samples_and_unique_receipts'],'retained':d['result']['total_retained_samples_and_receipts']})
(b/'TEXT-CODEC-FULL-ABBA.json').write_text(json.dumps({'qualification':False,'scope':'UNQUALIFIED fixedA-B-B-A wholepollerCPU comparison,not15sacceptance. SameCloudhost,3CPUs,overlay,unenforcedlimits.100samplematureanalysiswindow,all24knewrecordsretained.','trials':rows},indent=2)+'\n')
print(json.dumps(rows),flush=True)
