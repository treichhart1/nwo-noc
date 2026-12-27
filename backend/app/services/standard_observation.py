"""Counter interpretation and evidence for standard SNMP and reachability samples.

Pure functions over stored evidence. A rate exists only when two readings are
proven to belong to one continuous counter; anything else is None with a reason.
"""
from datetime import timedelta
from statistics import mean

TICKS = 2 ** 32
MAX_GAP_SECONDS = 900
FLAP_WINDOW_SECONDS = 3600
ROUTING_MEMORY_SECONDS = 86400
MIN_FRAME_BITS = 672  # 64-byte frame, preamble and inter-frame gap.
RATE_FIELDS = ('rx_mbps', 'tx_mbps', 'rx_pps', 'tx_pps', 'utilization_percent',
               'rx_errors_per_second', 'tx_errors_per_second', 'rx_discards_per_second', 'tx_discards_per_second')
DOWN = {'down', 'not_present', 'lower_layer_down'}


def continuity(before, after, elapsed):
    """Compare sysUpTime progress with the clock. Returns (reason, seconds)."""
    if before is None or after is None:
        return 'uptime_unavailable', None
    if not 0 < elapsed <= MAX_GAP_SECONDS:
        return 'observation_gap', None
    # Modular progress covers the 497-day sysUpTime wrap; a reboot does not
    # advance by the elapsed time, even when the new uptime is larger.
    progress = ((after - before) % TICKS) / 100
    if abs(progress - elapsed) > max(5, elapsed * .05):
        return 'device_restarted', None
    return None, progress


def advance(before, after, bits, seconds, ceiling):
    """Counter increase, or None with a reason. ceiling: units per second."""
    if before is None or after is None:
        return None, 'unavailable'
    if bits == 64:
        return (after - before, None) if after >= before else (None, 'counter_reset')
    # A 32-bit counter can wrap unseen; only a known speed bounds how often.
    if not ceiling:
        return None, 'speed_unknown_for_32bit_counter'
    if seconds >= TICKS / ceiling:
        return None, 'polling_too_slow_for_32bit_counter'
    delta = (after - before) % TICKS
    if delta > ceiling * seconds * 1.1:
        return None, 'counter_reset'
    return delta, None


def interface_rates(previous, current, elapsed):
    """Rates for one enrolled interface. previous/current are stored readings."""
    empty = dict.fromkeys(RATE_FIELDS)
    if current['state'] != 'ok':
        return empty, current['state']
    if not previous or previous.get('state') != 'ok':
        return empty, 'baseline'
    if any(previous.get(k) != current.get(k) for k in ('identity', 'type')):
        return empty, 'identity_changed'
    reason, seconds = continuity(previous.get('uptime_ticks'), current.get('uptime_ticks'), elapsed)
    if reason:
        return empty, reason
    if previous.get('discontinuity_ticks') != current.get('discontinuity_ticks'):
        return empty, 'counter_discontinuity'
    speed = current.get('speed_bps')
    out, reasons = dict(empty), []
    for side in ('rx', 'tx'):
        if previous.get('counter_bits') == current.get('counter_bits') and current.get('counter_bits'):
            octets, why = advance(previous.get(side + '_octets'), current.get(side + '_octets'),
                                  current['counter_bits'], seconds, speed / 8 if speed else None)
            if octets is not None:
                out[side + '_mbps'] = octets * 8 / seconds / 1e6
            else:
                reasons.append(why)
        else:
            reasons.append('counter_width_changed' if current.get('counter_bits') else 'unavailable')
        if previous.get('packet_bits') == current.get('packet_bits') and current.get('packet_bits'):
            packets, _ = advance(previous.get(side + '_packets'), current.get(side + '_packets'),
                                 current['packet_bits'], seconds, speed / MIN_FRAME_BITS if speed else None)
            out[side + '_pps'] = packets / seconds if packets is not None else None
        for kind in ('errors', 'discards'):
            a, b = previous.get(f'{side}_{kind}'), current.get(f'{side}_{kind}')
            # Counter32 only: a decrease is a reset or a wrap and stays unknown.
            out[f'{side}_{kind}_per_second'] = (b - a) / seconds if a is not None and b is not None and b >= a else None
    rates = [out['rx_mbps'], out['tx_mbps']]
    if speed and speed == previous.get('speed_bps') and all(r is not None for r in rates):
        used = max(rates) * 1e8 / speed
        # Tunnels and aggregates may report a nominal speed below real traffic.
        if used <= 110:
            out['utilization_percent'] = min(100.0, used)
        else:
            reasons.append('reported_speed_inconsistent')
    return out, reasons[0] if reasons else 'measured'


def transitions(previous, current, at, continuous):
    """Recent link changes, including one that came and went between polls."""
    events = [e for e in (previous or {}).get('changes', []) if at.timestamp() - FLAP_WINDOW_SECONDS < e <= at.timestamp()]
    if continuous and previous.get('state') == current['state'] == 'ok':
        same_admin = previous.get('admin') == current.get('admin') == 'up'
        moved = previous.get('last_change_ticks') is not None and previous.get('last_change_ticks') != current.get('last_change_ticks')
        changed = previous.get('oper') != current.get('oper')
        if same_admin and (changed or moved):
            # ifLastChange that moved without a visible state change is two transitions.
            events += [at.timestamp()] * (1 if changed else 2)
    return events[-50:]


def enrich_standard(snapshot, previous, previous_at, at):
    """Add rates, transitions and UPS transfer evidence to a validated snapshot."""
    values = snapshot.model_dump(mode='json')
    previous = previous or {}
    elapsed = (at - previous_at).total_seconds() if previous_at else 0
    reason, _ = continuity(previous.get('uptime_ticks'), values['uptime_ticks'], elapsed)
    values['continuity'] = 'baseline' if not previous else reason or 'continuous'
    old = {i['index']: i for i in previous.get('interfaces', []) if isinstance(i, dict) and 'index' in i}
    for item in values['interfaces']:
        prior = old.get(item['index'])
        item['rates'], item['rate_state'] = interface_rates(prior, item, elapsed)
        continuous = bool(prior) and continuity(prior.get('uptime_ticks'), item['uptime_ticks'], elapsed)[0] is None
        item['changes'] = transitions(prior, item, at, continuous)
    ups, prior = values.get('ups'), previous.get('ups') or {}
    if ups:
        events = [e for e in prior.get('transfers', []) if 0 <= at.timestamp() - e['at'] <= 86400]
        a, b = prior.get('output_source'), ups.get('output_source')
        if a and b and a != b:
            events.append({'at': at.timestamp(), 'from': a, 'to': b})
        ups['transfers'] = events[-50:]
        a, b = prior.get('input_line_bads'), ups.get('input_line_bads')
        ups['input_line_bads_delta'] = b - a if reason is None and a is not None and b is not None and b >= a else None
    values['routing'] = routing_memory(values['routing'], previous.get('routing', []), at, enrolled=True)
    return values


def routing_memory(current, previous, at, *, enrolled=False, comparable=True):
    """Carry state history. A table that drops a dead neighbor is still evidence.

    RouterOS lists only present OSPF neighbors: one that was Full and is no
    longer listed is reported absent for a day instead of silently vanishing.
    """
    old = {(r.get('protocol'), r.get('peer')): r for r in previous if isinstance(r, dict)}
    out, seen = [], set()
    for row in current:
        key = (row['protocol'], row['peer'])
        prior = old.get(key) or {}
        seen.add(key)
        changes = [e for e in prior.get('changes', []) if 0 <= at.timestamp() - e['at'] <= ROUTING_MEMORY_SECONDS]
        if prior.get('state') and prior['state'] != row['state']:
            changes.append({'at': at.timestamp(), 'from': prior['state'], 'to': row['state']})
        out.append(row | {'changes': changes[-20:], 'last_up_at': at.timestamp() if row['status'] == 'up' else prior.get('last_up_at')})
    if not enrolled and comparable:
        for key, prior in sorted(old.items(), key=str):
            if key in seen or not prior.get('last_up_at') or at.timestamp() - prior['last_up_at'] > ROUTING_MEMORY_SECONDS:
                continue
            changes = list(prior.get('changes', []))
            if prior.get('state') != 'absent':
                changes.append({'at': at.timestamp(), 'from': prior.get('state'), 'to': 'absent'})
            # RouterOS keeps a failed BGP session listed; a missing one was removed
            # or disabled by an administrator, which is not a session failure.
            out.append(prior | {'state': 'absent', 'status': 'down' if key[0] == 'ospf' else None, 'changes': changes[-20:]})
    return out[:64]


def number(value):
    return value if type(value) in (int, float) else None


def recent_changes(row, at, seconds=FLAP_WINDOW_SECONDS):
    return sum(0 <= at.timestamp() - e['at'] <= seconds for e in row.get('changes', []) if isinstance(e, dict))


def routing_points(rows, item, at, limit):
    for row in rows[:limit]:
        item(f"{row['protocol']}:{row['peer']}"[:40], {'flaps': recent_changes(row, at)},
             ethernet=row.get('status'), context=('routing',))


def standard_points(value, item, at):
    uptime = value['uptime_ticks'] / 100
    env = {s['role']: s['value'] for s in value.get('sensors', []) if s['state'] == 'ok'}
    ups = value.get('ups') or {}
    item('system', {
        'uptime': uptime, 'cpu': number(value.get('cpu_percent')), 'memory': number(value.get('ram_percent')),
        'temperature': number(env.get('equipment_temperature')), 'cabinet_temperature': number(env.get('cabinet_temperature')),
        'humidity': number(env.get('humidity')), 'dc_voltage': number(env.get('dc_voltage')),
        'charge': number(ups.get('charge_percent')), 'load': number(ups.get('load_percent')),
        'input_voltage': number(ups.get('input_voltage')), 'output_voltage': number(ups.get('output_voltage')),
        'sensor_states': float(len(env)) if env else None,
        'ups_states': 1.0 if ups.get('output_source') or ups.get('battery_status') else None,
    }, context=('standard', value['profile']))
    for i in value.get('interfaces', []):
        rates = i.get('rates') or {}

        def total(kind):
            pair = [rates.get(f'{side}_{kind}_per_second') for side in ('rx', 'tx')]
            return sum(pair) if all(p is not None for p in pair) else None

        status = None
        if i['state'] == 'ok':
            status = ('disabled' if i.get('admin') == 'down' else 'up' if i.get('oper') == 'up'
                      else 'down' if i.get('admin') == 'up' and i.get('oper') in DOWN else None)
        item(f"if:{i['index']}", {
            'utilization': number(rates.get('utilization_percent')), 'errors': total('errors'), 'discards': total('discards'),
            'flaps': len(i.get('changes', [])) if i['state'] == 'ok' else None, 'uptime': (i.get('uptime_ticks') or 0) / 100 or None,
        }, ethernet=status, context=('interface', i['identity']))
    routing_points(value.get('routing', []), item, at, 15)


def reachability_points(value, item):
    received = value['received'] > 0
    item('reach', {'loss': number(value['loss_percent']), 'latency': number(value.get('latency_avg_ms'))},
         ethernet='up' if received else 'down', context=('icmp', value['sent']))


def specifications(series, policy):
    """Rules for series that only the new collectors produce."""
    if series == 'reach':
        return {
            'device_unreachable': ('ethernet_status', lambda v: v == 'down', lambda v: v == 'up', 'reachability', 'critical'),
            # Total loss is unreachability, not a second alert about quality.
            'high_packet_loss': ('loss', lambda v: policy.loss_enter <= v < 100, lambda v: v <= policy.loss_clear, 'reachability', 'warning'),
            'high_latency': ('latency', lambda v: v >= policy.latency_enter, lambda v: v <= policy.latency_clear, 'reachability', 'warning'),
        }
    if series.startswith('if:'):
        return {
            'interface_down': ('ethernet_status', lambda v: v == 'down', lambda v: v in {'up', 'disabled'}, 'interface', 'critical'),
            'interface_flapping': ('flaps', lambda v: v >= policy.flap_enter, lambda v: v <= policy.flap_clear, 'interface', 'warning'),
            'interface_errors': ('errors', lambda v: v >= policy.error_rate_enter, lambda v: v <= policy.error_rate_clear, 'interface', 'warning'),
            'interface_discards': ('discards', lambda v: v >= policy.discard_rate_enter, lambda v: v <= policy.discard_rate_clear, 'interface', 'warning'),
            'interface_utilization': ('utilization', lambda v: v >= policy.utilization_enter, lambda v: v <= policy.utilization_clear, 'interface', 'warning'),
        }
    if series.startswith(('bgp:', 'ospf:')):
        name = series.split(':', 1)[0]
        return {
            f'{name}_session_down': ('ethernet_status', lambda v: v == 'down', lambda v: v == 'up', 'routing', 'critical'),
            f'{name}_flapping': ('flaps', lambda v: v >= policy.flap_enter, lambda v: v <= policy.flap_clear, 'routing', 'warning'),
        }
    if series == 'system':
        return {}  # CPU, power and environment are evaluated once, by tower health.
    return None


def tower_values(value):
    """Tower-health metrics and power from one stored standard observation."""
    metrics = {'collector_ok': True, 'reachable': True, 'uptime_seconds': float(min(value['uptime_ticks'] / 100, 315360000))}
    power, unavailable = {}, {}

    def put(target, name, reading):
        if reading is not None:
            target[name] = reading

    put(metrics, 'cpu_percent', value.get('cpu_percent'))
    put(metrics, 'memory_percent', value.get('ram_percent'))
    names = {'equipment_temperature': (metrics, 'temperature_c'), 'cabinet_temperature': (metrics, 'cabinet_temperature_c'),
             'humidity': (metrics, 'humidity_percent'), 'door_open': (metrics, 'door_open'), 'dc_voltage': (power, 'dc_voltage'),
             'battery_voltage': (power, 'battery_voltage'), 'ac_present': (power, 'ac_present'), 'supply_ok': (power, 'supply_ok')}
    for sensor in value.get('sensors', []):
        target, name = names[sensor['role']]
        reading = sensor['value']
        if sensor['state'] == 'ok':
            put(target, name, reading if isinstance(reading, bool) else float(reading))
        else:
            unavailable[name] = 'unsupported' if sensor['state'] == 'absent' else 'invalid'
    ups = value.get('ups')
    if ups:
        source, battery = ups.get('output_source'), ups.get('battery_status')
        if battery in {'low', 'depleted'}:
            state = 'low_battery'
        elif source == 'battery':
            state = 'on_battery'
        elif source == 'none':
            state = 'fault'
        elif source in {'normal', 'booster', 'reducer'}:
            state = 'online'
        else:
            state = 'unknown'  # Bypass and other sources do not state protection.
        power['ups_state'] = state
        if source == 'battery':
            power['charge_state'] = 'discharging'
        for name, key in {'battery_voltage': 'battery_voltage', 'reported_runtime_minutes': 'runtime_minutes', 'load_watts': 'output_watts',
                          'battery_charge_percent': 'charge_percent', 'input_voltage': 'input_voltage', 'output_voltage': 'output_voltage',
                          'ups_load_percent': 'load_percent', 'battery_temperature_c': 'battery_temperature_c'}.items():
            if ups.get(key) is not None:
                power[name] = float(ups[key])
        put(power, 'ac_present', ups.get('ac_present'))
    interfaces = [i for i in value.get('interfaces', []) if i['state'] == 'ok' and i.get('admin') == 'up']
    if interfaces and all(i.get('oper') in DOWN | {'up'} for i in interfaces):
        metrics['interface_up'] = all(i['oper'] == 'up' for i in interfaces)
    return metrics, power, {k: v for k, v in unavailable.items() if k not in metrics and k not in power}


def summarize(points, limit=240):
    """Average (time, value) pairs into at most `limit` buckets; gaps stay gaps."""
    if len(points) <= limit:
        return points
    start, end = points[0][0], points[-1][0]
    width = max((end - start) / limit, timedelta(seconds=1))
    buckets = {}
    for at, value in points:
        buckets.setdefault(min(limit - 1, int((at - start) / width)), []).append((at, value))
    return [(rows[len(rows) // 2][0], {k: (mean(known) if (known := [r[1].get(k) for r in rows if r[1].get(k) is not None]) else None)
             for k in rows[0][1]}) for _, rows in sorted(buckets.items())]
