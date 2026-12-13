"""Private external-runner staging and bounded diagnostic progress; no tuning."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time


@contextmanager
def readable_fixture(driver):
    """Bind individual regular files, not the private source parent directory."""
    with tempfile.TemporaryDirectory(prefix='noc-storage-fixture-') as directory:
        files={}
        for source in (Path(driver), Path(__file__)):
            if source.is_symlink() or not source.is_file():
                raise ValueError('Regular reviewed fixture required')
            raw=source.read_bytes()
            target=Path(directory)/source.name
            target.write_bytes(raw)
            target.chmod(0o444)
            files[source.name]={'path':str(target),'sha256':hashlib.sha256(raw).hexdigest()}
        yield files


def fixture_mounts(files):
    return [part for name,row in files.items() for part in
            ('--mount',f"type=bind,src={row['path']},dst=/diagnostic/{name},readonly")]


def check_readable(backend, files, run):
    code="import hashlib,json; from pathlib import Path; expected=json.loads("+repr(json.dumps({n:r['sha256'] for n,r in files.items()}))+ "); actual={n:hashlib.sha256(Path('/diagnostic',n).read_bytes()).hexdigest() for n in expected}; assert actual==expected; [compile(Path('/diagnostic',n).read_bytes(),n,'exec') for n in expected]; print(json.dumps({'fixture_readability':'PASS','sha256':actual}))"
    result=run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',
                '--security-opt','no-new-privileges','--cpus','2','--memory','768m',
                *fixture_mounts(files),'--entrypoint','python',backend,'-c',code],timeout=30)
    return json.loads(result.stdout)


class Progress:
    """Bounded metadata only; emit no SQL, payloads or exception messages."""
    def __init__(self, interval=15):
        self.started=time.monotonic();self.phase='fixture_import';self.round=0
        self.last_completed_phase=None;self.last_completed_round=0
        self.lock=threading.Lock();self.output_lock=threading.Lock();self.stop=threading.Event()
        self.thread=threading.Thread(target=self._heartbeat,daemon=True)
        self.interval=interval

    def emit(self, event='heartbeat'):
        with self.lock:
            row={'runner_progress':True,'event':event,'phase':self.phase,'round':self.round,
                 'last_completed_phase':self.last_completed_phase,
                 'last_completed_round':self.last_completed_round,
                 'elapsed_seconds':round(time.monotonic()-self.started,3),
                 'at':datetime.now(timezone.utc).isoformat()}
        self.write(row)

    def write(self,row):
        encoded=json.dumps(row)
        with self.output_lock:print(encoded,flush=True)

    def enter(self, phase, *, round_number=None):
        with self.lock:
            self.phase=phase
            if round_number is not None:self.round=round_number
        self.emit('phase_start')

    def complete(self, phase, *, round_number=None):
        with self.lock:
            self.last_completed_phase=phase
            if round_number is not None:self.last_completed_round=round_number
        self.emit('phase_complete')

    def _heartbeat(self):
        while not self.stop.wait(self.interval):self.emit()

    def start(self):self.emit('start');self.thread.start()

    def close(self):self.stop.set();self.thread.join(timeout=2)


def last_progress(path):
    # Bounded tail read even if a fixture serializes a very large final record.
    with Path(path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-262144))
        lines=stream.read().decode(errors='replace').splitlines()
    for line in reversed(lines):
        try:row=json.loads(line)
        except ValueError:continue
        if row.get('runner_progress') is True:return row
    return None


def attach(container, output, *, timeout, run, heartbeat=15):
    """Retain private stdout/stderr on every exit. Timeout never grants PASS."""
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    stdout=output.with_suffix('.attach.stdout.log');stderr=output.with_suffix('.attach.stderr.log')
    resource_file=output.with_suffix('.attach.resources.jsonl')
    def private(path):return open(path,'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600))
    started=time.monotonic();timed_out=False;last_seen=None;deadline_progress=None
    ticks=0
    with private(stdout) as out, private(stderr) as err, private(resource_file) as resource_stream:
        process=subprocess.Popen(['docker','start','--attach',container],stdout=out,stderr=err,text=True)
        try:
            while True:
                remaining=timeout-(time.monotonic()-started)
                if remaining<=0:timed_out=True;break
                try:process.wait(timeout=min(heartbeat,remaining));break
                except subprocess.TimeoutExpired:
                    last_seen=last_progress(stdout) or last_seen
                    ticks+=1
                    if ticks%4==0 and timeout-(time.monotonic()-started)>5:
                        sample={'at':datetime.now(timezone.utc).isoformat(),'elapsed_seconds':round(time.monotonic()-started,3)}
                        try:
                            result=run(['docker','stats','--no-stream','--format','{{json .}}',container],check=False,timeout=5)
                            data=json.loads(result.stdout) if result.returncode==0 else {}
                            sample['resources']={k:data[k] for k in ('CPUPerc','MemUsage','MemPerc','BlockIO','PIDs') if k in data}
                            sample['available']=bool(sample['resources'])
                        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):sample['available']=False
                        resource_stream.write(json.dumps(sample)+'\n');resource_stream.flush()
                    print(json.dumps({'runner_heartbeat':True,'elapsed_seconds':round(time.monotonic()-started,3),
                                      'last_progress':last_seen}),flush=True)
            if timed_out:
                deadline_progress=last_progress(stdout) or last_seen
                # Let the fixture's SIGTERM handler retain its partial event record.
                try:run(['docker','stop','--time','20',container],check=False,timeout=30)
                except (OSError,subprocess.SubprocessError,RuntimeError):pass
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)
        finally:
            if process.poll() is None:process.kill();process.wait(timeout=10)
    diagnostics={}
    for label,args in [('state',['docker','inspect','--format','{{json .State}}',container]),
                       ('resources',['docker','stats','--no-stream','--format','{{json .}}',container])]:
        try:
            result=run(args,check=False,timeout=15)
            if result.returncode==0:
                row=json.loads(result.stdout)
                # Never retain complete inspect/config/env or daemon error strings.
                allowed=('Status','Running','OOMKilled','ExitCode','StartedAt','FinishedAt') if label=='state' else ('CPUPerc','MemUsage','MemPerc','BlockIO','PIDs')
                diagnostics[label]={k:row[k] for k in allowed if k in row}
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):diagnostics[label]={'available':False}
    summary={'timed_out':timed_out,'timeout_seconds':timeout,'elapsed_seconds':round(time.monotonic()-started,3),
             'return_code':process.returncode,'last_progress':last_progress(stdout) or last_seen,'deadline_progress':deadline_progress,'diagnostics':diagnostics,
             'stdout_file':stdout.name,'stderr_file':stderr.name,'resource_file':resource_file.name,'qualification_passed':False}
    with private(output.with_suffix('.attach.json')) as stream:json.dump(summary,stream,indent=2)
    # Only synthetic fixture output is captured; redact the fixed fixture password.
    rawerr=stderr.read_text().replace('synthetic-ci-only','[REDACTED]');stderr.write_text(rawerr)
    result=subprocess.CompletedProcess(['docker','start','--attach',container],process.returncode,stdout.read_text(),rawerr)
    if timed_out:
        progress=summary['deadline_progress'] or {}
        raise TimeoutError('Storage diagnostic timed out; active phase='+str(progress.get('phase','NOT VERIFIED'))+' round='+str(progress.get('round','NOT VERIFIED'))+' last completed phase='+str(progress.get('last_completed_phase','NOT VERIFIED'))+' last verified round='+str(progress.get('last_completed_round','NOT VERIFIED'))+'; protected evidence: '+str(output.with_suffix('.attach.json')))
    return result
