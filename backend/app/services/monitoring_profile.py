"""Bounded synthetic polling profiles; never SQL, parameters or credentials."""
from collections import defaultdict
from contextlib import contextmanager
from threading import Lock, local, Event, Thread, get_ident
from time import perf_counter_ns, thread_time_ns
import sys


class PollProfile:
    """Inclusive concurrent wall time is not summed into end-to-end latency."""
    def __init__(self, *, stack_profile=False):
        self._lock = Lock()
        self._local = local()
        self._data = defaultdict(lambda: [0, 0, 0])
        self.stack_profile = stack_profile
        self._workers = set()
        self._stacks = defaultdict(lambda: [0, 0])
        self._stop = Event()
        self._sampler = None
        self._lock_delay = [0, 0, 0]

    @property
    def phase(self):
        return getattr(self._local, 'phase', 'coordinator')

    def record(self, name, elapsed_ns):
        waiting = perf_counter_ns()
        with self._lock:
            delay = perf_counter_ns() - waiting
            self._lock_delay[0] += 1
            self._lock_delay[1] += delay
            self._lock_delay[2] = max(self._lock_delay[2], delay)
            row = self._data[name]
            row[0] += 1
            row[1] += elapsed_ns
            row[2] = max(row[2], elapsed_ns)

    @contextmanager
    def measure(self, name):
        previous = self.phase
        self._local.phase = name
        start = perf_counter_ns()
        try:
            yield
        finally:
            self.record(name, perf_counter_ns() - start)
            self._local.phase = previous

    def wrap(self, name, fn):
        def measured(*args, **kwargs):
            worker = name == 'scheduler.execute'
            cpu = thread_time_ns() if name in {'scheduler.execute','alerts.process','alerts.rules','storage.stage','outbox.put','outbox.acknowledge'} else None
            if worker and self.stack_profile:
                with self._lock:
                    self._workers.add(get_ident())
            try:
                with self.measure(name):
                    return fn(*args, **kwargs)
            finally:
                if cpu is not None:
                    self.record('thread_cpu.' + name, thread_time_ns() - cpu)
                    if worker and self.stack_profile:
                        with self._lock:
                            self._workers.discard(get_ident())
        return measured

    def start_sampler(self):
        if not self.stack_profile:
            return
        self._sampler = Thread(target=self._sample, name='offline-poll-stack-sampler', daemon=True)
        self._sampler.start()

    def close_sampler(self):
        self._stop.set()
        if self._sampler:
            self._sampler.join(timeout=5)
            if self._sampler.is_alive():
                raise RuntimeError('Diagnostic sampling thread did not stop')

    def _sample(self):
        while not self._stop.wait(.01):
            with self._lock:
                workers = tuple(self._workers)
            frames = sys._current_frames()
            counts = defaultdict(lambda: [0, 0])
            for worker in workers:
                frame = frames.get(worker)
                leaf = True
                seen = set()
                while frame:
                    code = frame.f_code
                    key = code.co_filename.rsplit('/', 1)[-1] + ':' + str(code.co_firstlineno) + ':' + code.co_name
                    if key not in seen:
                        counts[key][0] += 1
                        counts[key][1] += int(leaf)
                        seen.add(key)
                    leaf = False
                    frame = frame.f_back
            # Do not retain frames, locals, arguments, payloads or exceptions.
            frame = None
            frames.clear()
            with self._lock:
                for key, values in counts.items():
                    self._stacks[key][0] += values[0]
                    self._stacks[key][1] += values[1]

    def stack_snapshot(self):
        with self._lock:
            return {'scope': '10ms registered-worker wall-stack samples; GIL/scheduling biased, not function CPU seconds. No frame locals.',
                    'functions': [{'function': k, 'inclusive_samples': v[0], 'leaf_samples': v[1]}
                                  for k, v in sorted(self._stacks.items(), key=lambda item: item[1][1], reverse=True)[:200]]}

    def lock_snapshot(self):
        with self._lock:
            v = self._lock_delay
            return {'acquisitions': v[0], 'total_ms': round(v[1]/1e6,3), 'max_ms': round(v[2]/1e6,3),
                    'scope': 'Diagnostic aggregation lock acquisition delay includes descheduling; not proof of application-lock contention.'}

    def reset(self):
        with self._lock:
            self._data.clear()
            self._stacks.clear()
            self._lock_delay = [0, 0, 0]

    def snapshot(self):
        with self._lock:
            return {k: {'calls': v[0], 'total_ms': round(v[1] / 1e6, 3),
                        'max_ms': round(v[2] / 1e6, 3)}
                    for k, v in sorted(self._data.items())}
