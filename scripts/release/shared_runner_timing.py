"""Shared CI runners: every integrity gate stays mandatory; round time is a recorded diagnostic.

Policy: docs/release/PERFORMANCE-POLICY.md. The unchanged gates in pilot_benchmark decide everything.
This only separates "a complete, durable run was slower than 15 seconds" from every other failure.
It never turns a slow run into a pass, and it never qualifies performance.
"""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path

from pilot_benchmark import require_acceptance, require_soak

TARGET = 15
# The sustained profile starts a round every 30 seconds. Slower than that is a defect on any machine.
SCHEDULE = 30
GATES = {'standard': require_acceptance, 'sustained': require_soak}
REPORTS = {'standard': 'benchmark.json', 'sustained': 'soak.json'}
WITHIN, OVER = 'WITHIN_TARGET', 'OVER_TARGET'


def seconds(result):
    value = result.get('elapsed_seconds')
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError('Invalid round time')
    return value


def classify(report, profile):
    """Raise for any failure other than round time. Return the timing diagnostic."""
    gate = GATES[profile]
    if report.get('cleanup_errors'):
        raise ValueError('Benchmark cleanup incomplete')
    if 'support_load_limits' not in report or report.get('support_load', {}).get('status') != 'PASS':
        raise ValueError('The original workload includes the concurrent support load')
    rounds = [(row, result, seconds(result)) for row in report.get('records', []) for result in row.get('rounds', [])]
    required = [value for row, _, value in rounds if row.get('devices') == 1000]
    if not required or report.get('max_seconds') != max(required) or report.get('target_status') != ('PASS' if max(required) <= TARGET else 'FAIL'):
        raise ValueError('Benchmark summary does not match its own rounds')
    if max(value for _, _, value in rounds) > SCHEDULE:
        raise ValueError('A round took longer than the 30-second schedule')
    if max(required) <= TARGET:
        gate(report)
    else:
        # Same unchanged gate on a copy that differs only in the slow round times.
        timed = copy.deepcopy(report)
        timed['target_status'] = 'PASS'
        for row in timed['records']:
            for result in row['rounds']:
                result['elapsed_seconds'] = min(result['elapsed_seconds'], TARGET)
        gate(timed)
    slow = [{'repeat': row.get('repeat'), 'round': result['round'], 'seconds': value}
            for row, result, value in rounds if row.get('devices') == 1000 and value > TARGET]
    return {'profile': profile, 'timing': OVER if slow else WITHIN, 'authoritative': False, 'integrity': 'PASS',
            'target_seconds': TARGET, 'measured_rounds': len(required), 'max_seconds': max(required),
            'rounds_over_target': slow, 'backend': report.get('backend'), 'postgres': report.get('postgres'),
            'scope': 'Shared CI runner diagnostic. Performance is qualified only on the dedicated host.'}


def record(path, profile, returncode):
    """Bind the diagnostic to the report bytes and to the benchmark's own exit code."""
    raw = path.read_bytes()
    result = classify(json.loads(raw), profile)
    if returncode != (1 if result['timing'] == OVER else 0):
        raise ValueError(f'Benchmark exit code {returncode} does not match its report')
    return {**result, 'report': path.name, 'report_sha256': hashlib.sha256(raw).hexdigest()}


def readiness(diagnostics, source):
    raw = source.read_bytes()
    matrix = json.loads(raw)
    matrix['template_sha256'] = hashlib.sha256(raw).hexdigest()
    rows = [row for row in matrix['rows'] if row['id'] == 'Monitoring soak']
    if len(rows) != 1:
        raise ValueError('Exactly one monitoring soak row required')
    rows[0].update(status='OPERATOR ACTION REQUIRED',
                   evidence='Not qualified. Shared-runner diagnostics only: ' + '; '.join(
                       f"{d['profile']} {d['timing']}, slowest {d['max_seconds']} s, SHA256 {d['report_sha256']}" for d in diagnostics),
                   operator_action='Run the original, combined and six-hour phases on the dedicated host, then review the evidence.')
    matrix['decision'] = 'NO-GO'
    return matrix


def write_new(path, value):
    with path.open('x') as stream:
        stream.write(json.dumps(value, indent=2) + '\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=tuple(GATES), required=True)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--benchmark-exit', type=int, required=True)
    parser.add_argument('--readiness-template', type=Path)
    args = parser.parse_args(argv)
    result = record(args.directory / REPORTS[args.profile], args.profile, args.benchmark_exit)
    write_new(args.directory / f'timing-{args.profile}.json', result)
    if args.readiness_template:
        diagnostics = [json.loads((args.directory / f'timing-{name}.json').read_text()) for name in GATES]
        write_new(args.directory / 'readiness.json', readiness(diagnostics, args.readiness_template))
    text = (f"{args.profile}: {result['measured_rounds']} rounds, slowest {result['max_seconds']} s, "
            f"{len(result['rounds_over_target'])} over {TARGET} s. Not a qualification result.")
    if result['timing'] == OVER:
        print(f'::warning title=Shared-runner timing over target::{text}')
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a') as stream:
            stream.write(f"- Shared-runner timing diagnostic, {result['timing']}: {text}\n")
    print(json.dumps(result))


if __name__ == '__main__':
    main()
