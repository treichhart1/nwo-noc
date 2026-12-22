"""Correlate retained UTC intervals, not exclusive PostgreSQL causation.

Counters can lag. Boundary samples bracket, rather than exactly equal, each
round. Host block-device utilization is an estimate, not device saturation proof.
"""
from datetime import datetime
import statistics
import math
from pg_storage import difference


def stamp(value):
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo is None:raise ValueError('Timezone-aware observation required')
    return result


def distribution(events):
    values=sorted(e['duration_ns']/1e6 for e in events)
    if not values:return None
    return {'count':len(values),'min_ms':values[0],'median_ms':statistics.median(values),
            'p95_ms':values[math.ceil(.95*len(values))-1],
            'p99_ms':values[math.ceil(.99*len(values))-1],'max_ms':values[-1]}


def _counter(a,b):
    return b-a if type(a) in (int,float) and type(b) in (int,float) and math.isfinite(a) and math.isfinite(b) and b>=a else None


def block_intervals(before,after,seconds):
    rows={}
    for device,end in (after or {}).items():
        start=(before or {}).get(device)
        if start is None or start.get('name')!=end.get('name'):continue
        io=_counter(start.get('io_ms'),end.get('io_ms'))
        weighted=_counter(start.get('weighted_io_ms'),end.get('weighted_io_ms'))
        sectors=_counter(start.get('sectors_written'),end.get('sectors_written'))
        rows[device]={'device_name':end['name'],'in_flight_at_end':end['in_flight'],
            'write_bytes':sectors*512 if sectors is not None else None,
            'busy_fraction_estimate':io/(seconds*1000) if io is not None and seconds>0 else None,
            'average_queue_estimate':weighted/(seconds*1000) if weighted is not None and seconds>0 else None}
    return rows


def cpu_seconds(before,after):
    def parse(value):return {k:int(v) for k,v in (line.split() for line in value.splitlines())}
    try:
        delta=_counter(parse(before)['usage_usec'],parse(after)['usage_usec'])
        return delta/1e6 if delta is not None else None
    except (ValueError,KeyError,AttributeError):return None


def io_intervals(before,after):
    def parse(value):return {r.split()[0]:{k:int(v) for k,v in (x.split('=') for x in r.split()[1:])} for r in value.splitlines()}
    try:
        a,b=parse(before),parse(after)
        return {device:{key:_counter(a.get(device,{}).get(key),value) for key,value in row.items()} for device,row in b.items()}
    except (ValueError,AttributeError):return None


def summarize_trial(report):
    rounds=report['records'][0]['rounds']
    events=report['records'][0]['storage_transaction_events']['events']
    samples=report['storage_observations']['samples']
    output=[]
    for row in rounds:
        start,end=stamp(row['started_at']),stamp(row['completed_at'])
        prior=[s for s in samples if stamp(s['postgres']['observed_at'])<=start]
        later=[s for s in samples if stamp(s['postgres']['observed_at'])>=end]
        selected=[e for e in events if start<=stamp(e['started_at'])<end]
        value={'round':row['round'],'started_at':row['started_at'],'completed_at':row['completed_at'],
            'wall_seconds':row['elapsed_seconds'],'process_cpu_seconds':row['resources']['cpu_seconds'],
            'backend_cgroup_cpu_seconds':row['resources'].get('diagnostic_delta',{}).get('cgroup_v2',{}).get('cpu.stat',{}).get('usage_usec'),
            'commit_latency':distribution([e for e in selected if e['operation']=='transaction.commit']),
            'filesystem_fsync_latency':distribution([e for e in selected if e['operation']=='filesystem.fsync'])}
        if prior and later:
            a,b=prior[-1],later[0]
            seconds=(stamp(b['postgres']['observed_at'])-stamp(a['postgres']['observed_at'])).total_seconds()
            value['observation_boundary']={'before':a['postgres']['observed_at'],'after':b['postgres']['observed_at'],
                'pre_round_gap_seconds':(start-stamp(a['postgres']['observed_at'])).total_seconds(),
                'post_round_gap_seconds':(stamp(b['postgres']['observed_at'])-end).total_seconds(),
                'statistics_lag':'At least1second asynchronous; these are bracketing intervals, not exact transaction attribution'}
            value['postgres_delta']=difference(a['postgres'],b['postgres'])
            value['host_block_intervals']=block_intervals(a['host'].get('diskstats'),b['host'].get('diskstats'),seconds)
            value['pg_container_start']=a['postgres_container']
            value['pg_container_end']=b['postgres_container']
            value['pg_bracket_cpu_seconds']=cpu_seconds(a['postgres_container'].get('cpu.stat'),b['postgres_container'].get('cpu.stat'))
            value['pg_bracket_io']=io_intervals(a['postgres_container'].get('io.stat'),b['postgres_container'].get('io.stat'))
        else:
            value['postgres_delta']=None
            value['observation_boundary']={'status':'UNAVAILABLE; no complete bracketing observations'}
        output.append(value)
        if value['backend_cgroup_cpu_seconds'] is not None:value['backend_cgroup_cpu_seconds']/=1e6
    first=[s for s in samples if stamp(s['postgres']['observed_at'])<=stamp(rounds[0]['started_at'])]
    last=[s for s in samples if stamp(s['postgres']['observed_at'])>=stamp(rounds[-1]['completed_at'])]
    return {'rounds':output,'volume_device_numbers':report.get('volume_device_numbers'),
            'whole_measured_window':difference(first[-1]['postgres'],last[0]['postgres']) if first and last else None,
            'scope':'No negative/reset counters treated aszero. Host storage counters must not be summed across stacked devices. PG-container I/O is separately retained; residual host I/O is unattributed, not automatically external.'}
