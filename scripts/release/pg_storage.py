"""PG16-only, read-only storage observations; never acceptance or causal proof.

No SQL text, parameters, client addresses, credentials or relation contents are
collected. Statistics are cumulative, asynchronous and cluster-wide unless
explicitly identified as database-scoped. Observer queries add measured work.
"""
import json
import re
import subprocess
from threading import Event, Thread
import time
from datetime import datetime, timezone
from pathlib import Path


SQL = """SELECT json_build_object(
 'observed_at',clock_timestamp(),
 'version',current_setting('server_version_num')::int,
 'settings',(SELECT json_object_agg(name,setting) FROM pg_settings WHERE name IN
 ('track_io_timing','track_wal_io_timing','fsync','synchronous_commit',
  'full_page_writes','wal_compression','wal_buffers','max_wal_size',
  'min_wal_size','checkpoint_timeout','checkpoint_completion_target',
  'shared_buffers','bgwriter_delay','bgwriter_lru_maxpages','bgwriter_lru_multiplier',
  'commit_delay','commit_siblings','wal_sync_method','block_size')),
 'wal',(SELECT row_to_json(w) FROM pg_stat_wal w),
 'bgwriter',(SELECT row_to_json(b) FROM pg_stat_bgwriter b),
 'io',(SELECT json_agg(i ORDER BY backend_type,object,context) FROM pg_stat_io i),
 'databases',(SELECT json_agg(d ORDER BY datid) FROM
   (SELECT datid,xact_commit,xact_rollback,blks_read,blks_hit,tup_returned,
    tup_fetched,tup_inserted,tup_updated,tup_deleted,temp_bytes,deadlocks,
    blk_read_time,blk_write_time,stats_reset FROM pg_stat_database
    WHERE datname=current_database()) d),
 'tables',(SELECT json_agg(t ORDER BY relid) FROM
   (SELECT relid,schemaname,relname,n_tup_ins,n_tup_upd,n_tup_del,n_tup_hot_upd,
    n_live_tup,n_dead_tup,vacuum_count,autovacuum_count,analyze_count,autoanalyze_count
    FROM pg_stat_user_tables WHERE schemaname ~ '^noc92_bench_[0-9a-f]{12}$') t),
 'waits',(SELECT json_agg(a) FROM
   (SELECT backend_type,state,wait_event_type,wait_event,count(*) AS backends
    FROM pg_stat_activity WHERE pid<>pg_backend_pid()
    GROUP BY backend_type,state,wait_event_type,wait_event) a))"""


def normalize(value):
    """Disabled instrumentation is unavailable, including legitimate zero reads."""
    value = json.loads(json.dumps(value))
    if not 160000 <= value['version'] < 170000:
        raise ValueError('PostgreSQL16 statistics contract required')
    settings = value['settings']
    for key in ('fsync', 'synchronous_commit', 'full_page_writes'):
        if settings.get(key) != 'on':
            raise ValueError('Full PostgreSQL durability required')
    if settings.get('track_wal_io_timing') != 'on':
        for key in ('wal_write_time', 'wal_sync_time'):
            value['wal'][key] = None
    if settings.get('track_io_timing') != 'on':
        for row in value.get('io') or []:
            for key in ('read_time', 'write_time', 'writeback_time', 'extend_time', 'fsync_time'):
                row[key] = None
        for row in value.get('databases') or []:
            row['blk_read_time'] = row['blk_write_time'] = None
    return value


def counters(before, after, *, identity=()):
    """A reset or unavailable value is unknown, never a negative/zero delta."""
    if before.get('stats_reset') != after.get('stats_reset'):
        return {'valid': False, 'reason': 'Statistics reset changed'}
    result = {'valid': True}
    for key, value in after.items():
        if key in (*identity, 'stats_reset'):
            continue
        prior = before.get(key)
        result[key] = (value-prior if type(value) in (int, float)
                       and type(prior) in (int, float) and value >= prior else None)
        if type(value) in (int,float) and type(prior) in (int,float) and value<prior:
            result.update(valid=False,reason='Counter decreased; interval is not comparable')
    return result


def difference(before, after):
    result = {'scope': 'Asynchronous counter deltas, not per-transaction attribution',
              'started_at': before['observed_at'], 'completed_at': after['observed_at']}
    for group in ('wal', 'bgwriter'):
        result[group] = counters(before[group], after[group])
    for group, identity in (('io', ('backend_type', 'object', 'context')), ('databases', ('datid',))):
        prior = {tuple(row[k] for k in identity): row for row in before.get(group) or []}
        result[group] = []
        for row in after.get(group) or []:
            key = tuple(row[k] for k in identity)
            metadata = identity + (('op_bytes',) if group == 'io' else ())
            delta = counters(prior[key], row, identity=metadata) if key in prior else {
                'valid': False, 'reason': 'No matching prior observation'}
            if group == 'io' and key in prior and prior[key]['op_bytes'] != row['op_bytes']:
                delta = {'valid': False, 'reason': 'I/O operation size changed'}
            result[group].append({k: row[k] for k in metadata} | delta)
    return result


def database_snapshot(container):
    if not re.fullmatch(r'(noc119-bench-|noc140e-storage-)[0-9a-f]{10}-db', container):
        raise ValueError('Owned disposable benchmark container required')
    # One short-lived session: local cached statistics cleared, no global reset.
    query = 'SELECT pg_stat_clear_snapshot(); '+SQL
    completed = subprocess.run(['docker','exec',container,'psql','-X','-v','ON_ERROR_STOP=1',
        '-U','synthetic','-d','nwo_noc','-A','-t','-c',query],
        capture_output=True, text=True, timeout=10)
    if completed.returncode:
        raise RuntimeError('Disposable PG16 storage observation failed')
    try:
        # PG's json_agg may include newlines between rows; never truncate them.
        value = json.loads(completed.stdout.strip())
    except (ValueError, TypeError):
        raise ValueError('One complete PG16 observation required')
    return normalize(value)


def diskstats(content):
    """Linux block counters per device, never summed across stacked devices."""
    names = ('reads','reads_merged','sectors_read','read_ms','writes','writes_merged',
             'sectors_written','write_ms','in_flight','io_ms','weighted_io_ms')
    result = {}
    for line in content.splitlines():
        parts = line.split()
        if len(parts) < 14:
            raise ValueError('Incomplete Linux block statistics')
        result[parts[0]+':'+parts[1]] = {'name':parts[2]} | dict(zip(names,map(int,parts[3:14])))
    return result


def host_snapshot(proc=Path('/proc')):
    result = {'observed_at': datetime.now(timezone.utc).isoformat(),
              'scope':'Host-wide; cannot identify another process or sum stacked block devices'}
    for name in ('diskstats','vmstat','pressure/io'):
        try:
            content = (proc/name).read_text()
            if name == 'diskstats':
                value = diskstats(content)
            elif name == 'vmstat':
                value = {k:int(v) for k,v in (r.split() for r in content.splitlines())
                         if k in ('nr_dirty','nr_writeback','nr_dirtied','nr_written')}
            else:
                value = content.strip()
            result[name] = value
        except (OSError, ValueError):
            result[name] = None
    return result


def container_snapshot(container):
    """Read the actual PG process cgroup on the controller host, not our own."""
    result={'scope':'Dedicated PostgreSQL container, including observer psql processes'}
    try:
        process=subprocess.run(['docker','inspect','--format','{{.State.Pid}}',container],
            capture_output=True,text=True,check=True,timeout=5)
        pid=int(process.stdout.strip())
        if pid<=0:raise ValueError('No running PostgreSQL process')
        lines=Path('/proc',str(pid),'cgroup').read_text().splitlines()
        paths=[line.removeprefix('0::') for line in lines if line.startswith('0::')]
        if len(paths)!=1 or '..' in Path(paths[0]).parts:
            raise ValueError('Controller cannot identify PostgreSQL cgroup')
        root=Path('/sys/fs/cgroup')/paths[0].lstrip('/')
        quota=(root/'cpu.max').read_text().split()
        memory=(root/'memory.max').read_text().strip()
        if len(quota)!=2 or not all(x.isdecimal() for x in quota) or int(quota[1])<=0 or int(quota[0])!=2*int(quota[1]) or memory!='1073741824':
            raise ValueError('Actual PostgreSQL2CPU/1024MiB cgroup not verified')
        result['available']=True
        for name in ('cpu.stat','io.stat','io.pressure','memory.current','memory.peak','memory.events'):
            result[name]=(root/name).read_text().strip()
    except (OSError,ValueError,subprocess.SubprocessError):
        result.update(available=False,reason='Actual PostgreSQL cgroup unavailable; no host/self substitute')
    return result


class Sampler:
    """Bounded controller observations, retained on failure; no in-round file I/O."""
    def __init__(self,container):
        self.container=container
        self.samples=[]
        self.errors=[]
        self._stop=Event()
        self._thread=Thread(target=self._run,name='pg16-storage-observer')

    def _run(self):
        while not self._stop.is_set():
            if len(self.samples)>=10000:
                self.errors.append('Bounded observation capacity exceeded; diagnostic incomplete')
                return
            started=datetime.now(timezone.utc).isoformat()
            monotonic=time.monotonic_ns()
            try:
                self.samples.append({'started_at':started,'completed_at':datetime.now(timezone.utc).isoformat(),
                    'started_monotonic_ns':monotonic,'postgres':database_snapshot(self.container),
                    'postgres_container':container_snapshot(self.container),'host':host_snapshot()})
                self.samples[-1]['completed_at']=datetime.now(timezone.utc).isoformat()
            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
                self.errors.append({'at':started,'type':type(error).__name__})
            self._stop.wait(1)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set();self._thread.join(timeout=20)
        if self._thread.is_alive():raise RuntimeError('PG storage observer did not stop')
        return {'purpose':'SEPARATE STORAGE DIAGNOSTIC; NOT ACCEPTANCE','samples':self.samples,
                'errors':self.errors,'observer_effect':'Two read-only PG queries and process/cgroup/proc reads per sample; one controller thread; all variants use identical instrumentation. Snapshots stay in bounded controller memory until measurement ends. Stats may lag by at least1s. Host block devices must not be summed across stacked layers. No SQL or credentials captured.'}
