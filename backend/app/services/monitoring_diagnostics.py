"""Read-only synthetic-benchmark diagnostics; no collector or durability policy."""
import gc
import resource
import time
import sys
from collections import defaultdict
from pathlib import Path
from threading import Lock
from sqlalchemy.sql.expression import Executable, ClauseElement
from sqlalchemy.ext.compiler import compiles


class Explain(Executable, ClauseElement):
    inherit_cache = False

    def __init__(self, statement):
        self.statement = statement


@compiles(Explain)
def compile_explain(element, compiler, **kwargs):
    return 'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' + compiler.process(element.statement, **kwargs)


class RuntimeDiagnostics:
    def __init__(self):
        self.lock = Lock()
        self.starts = {}
        self.collections = defaultdict(lambda: [0, 0, 0, 0, 0])
        self.orm = defaultdict(int)
        self.added = defaultdict(int)
        self.connections = set()
        self.peak_connections = 0
        self.checkouts = self.checkins = 0
        self.failures = []

    def gc_event(self, phase, info):
        generation = info['generation']
        if phase == 'start':
            self.starts[generation] = time.perf_counter_ns()
        elif generation in self.starts:
            elapsed = time.perf_counter_ns() - self.starts.pop(generation)
            row = self.collections[generation]
            row[0] += 1
            row[1] += elapsed
            row[2] = max(row[2], elapsed)
            row[3] += info.get('collected', 0)
            row[4] += info.get('uncollectable', 0)

    def loaded(self, session, instance):
        with self.lock:
            self.orm[type(instance).__name__] += 1

    def created(self, session, instance):
        with self.lock:
            self.added[type(instance).__name__] += 1

    def checkout(self, connection, record, proxy):
        with self.lock:
            self.connections.add(id(record))
            self.checkouts += 1
            self.peak_connections = max(self.peak_connections, len(self.connections))

    def checkin(self, connection, record):
        with self.lock:
            self.connections.discard(id(record))
            self.checkins += 1

    def start(self):
        gc.callbacks.append(self.gc_event)

    def close(self):
        gc.callbacks.remove(self.gc_event)

    def reset(self):
        self.collections.clear()
        with self.lock:
            self.orm.clear()
            self.added.clear()
            self.checkouts = self.checkins = 0
            self.peak_connections = len(self.connections)

    def snapshot(self):
        with self.lock:
            return {
                'gc': {str(g): {'collections': v[0], 'total_ms': round(v[1]/1e6, 3),
                               'max_ms': round(v[2]/1e6, 3), 'collected': v[3],
                               'uncollectable': v[4]} for g, v in self.collections.items()},
                'gc_thresholds': list(gc.get_threshold()),
                'tracked_objects': len(gc.get_objects()),
                'allocated_blocks': sys.getallocatedblocks(),
                'orm_objects_loaded': dict(self.orm),
                'orm_objects_added': dict(self.added),
                'pool': {'checkouts': self.checkouts, 'checkins': self.checkins,
                         'checked_out': len(self.connections), 'peak_checked_out': self.peak_connections},
                'usage': usage(),
                'cpu': cpu_evidence(),
            }


def usage():
    v = resource.getrusage(resource.RUSAGE_SELF)
    return {'user_seconds': v.ru_utime, 'system_seconds': v.ru_stime,
            'voluntary_switches': v.ru_nvcsw, 'involuntary_switches': v.ru_nivcsw,
            'minor_faults': v.ru_minflt, 'major_faults': v.ru_majflt}


def cpu_evidence(proc=Path('/proc'), sys=Path('/sys/devices/system/cpu')):
    """Observed frequency is a snapshot, not proof of throttling or CPU steal."""
    result = {'model': None, 'reported_mhz': [], 'scaling_khz': [], 'host_cpu_ticks': None,
              'proc_unavailable': False, 'scaling_read_errors': 0,
              'scope': 'Guest-visible host counters/frequency; unavailable does not mean zero contention.'}
    try:
        for line in (proc/'cpuinfo').read_text().splitlines():
            if line.startswith('model name') and result['model'] is None:
                result['model'] = line.split(':', 1)[1].strip()[:160]
            if line.startswith('cpu MHz'):
                result['reported_mhz'].append(float(line.split(':', 1)[1]))
        result['host_cpu_ticks'] = [int(x) for x in (proc/'stat').read_text().splitlines()[0].split()[1:]]
    except (OSError, ValueError, IndexError):
        result['proc_unavailable'] = True
    for p in sorted(sys.glob('cpu[0-9]*/cpufreq/scaling_cur_freq'))[:256]:
        try:
            result['scaling_khz'].append(int(p.read_text()))
        except (OSError, ValueError):
            result['scaling_read_errors'] += 1
    return result
