"""Shared CI runners: only round time may differ from a pass. Synthetic records, no execution."""
import json
from pathlib import Path
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/release'))
import shared_runner_timing as timing
from test_monitoring_performance_gate import evidence as standard_evidence
from test_release_candidate_package import fixture, git, pkg
from test_release_hardening import evidence as sustained_evidence

EVIDENCE = {'standard': standard_evidence, 'sustained': sustained_evidence}
PROFILES = sorted(EVIDENCE)
TEMPLATE = ROOT / 'docs/release/NOC-140/PRODUCTION-BLOCKERS.json'


def report(profile, slowest=14.0):
    data = EVIDENCE[profile]()
    for row in data['records']:
        for result in row['rounds']:
            result['elapsed_seconds'] = 10.0
    data['records'][-1]['rounds'][3]['elapsed_seconds'] = slowest
    data.update(max_seconds=slowest, target_status='PASS' if slowest <= 15 else 'FAIL',
                support_load_limits={'cpus': 0.25}, support_load={'status': 'PASS'},
                backend='sha256:' + '0' * 64, postgres='sha256:' + '2' * 64)
    return data


@pytest.mark.parametrize('profile', PROFILES)
@pytest.mark.parametrize('slowest,expected', [(15.0, 'WITHIN_TARGET'), (15.001, 'OVER_TARGET'), (19.898, 'OVER_TARGET')])
def test_only_round_time_becomes_a_diagnostic(profile, slowest, expected):
    data = report(profile, slowest)
    before = json.dumps(data)
    result = timing.classify(data, profile)
    assert result['timing'] == expected and result['authoritative'] is False and result['max_seconds'] == slowest
    assert [row['seconds'] for row in result['rounds_over_target']] == ([slowest] if slowest > 15 else [])
    assert json.dumps(data) == before
    # The unchanged gate still rejects the same slow report.
    if slowest > 15:
        with pytest.raises(ValueError):
            timing.GATES[profile](data)


@pytest.mark.parametrize('profile', PROFILES)
@pytest.mark.parametrize('slowest', [14.0, 17.0])
@pytest.mark.parametrize('defect', ['samples', 'receipts', 'round_missing', 'fsync', 'durability', 'tmpfs', 'limits', 'sites',
                                    'threads', 'spool', 'support_failed', 'support_absent', 'cleanup', 'summary_hides_slow',
                                    'status_mismatch', 'nan', 'zero', 'beyond_schedule', 'interrupted', 'rounds_count', 'target'])
def test_every_other_failure_still_fails(profile, slowest, defect):
    data = report(profile, slowest)
    row = data['records'][-1]
    first = row['rounds'][0]
    if defect == 'samples': first['samples'] -= 1
    elif defect == 'receipts': row['samples_and_unique_receipts'] -= 1
    elif defect == 'round_missing': row['rounds'].pop()
    elif defect == 'fsync': first['phase_profile_inclusive']['durability.fsync']['calls'] -= 1
    elif defect == 'durability': data['postgres_settings'].remove('fsync=on')
    elif defect == 'tmpfs': data['volume_filesystems']['postgres'] = 'tmpfs'
    elif defect == 'limits': data['limits']['database_cpus'] = 4
    elif defect == 'sites': row['sites'] = 39
    elif defect == 'threads': row['concurrency'] = 16
    elif defect == 'spool': row['spool_parent'] = 'temporary'
    elif defect == 'support_failed': data['support_load']['status'] = 'FAIL'
    elif defect == 'support_absent': del data['support_load_limits']
    elif defect == 'cleanup': data['cleanup_errors'] = [{'operation': ['rm']}]
    elif defect == 'summary_hides_slow': data['max_seconds'] = 9.0
    elif defect == 'status_mismatch': data['target_status'] = 'FAIL' if slowest <= 15 else 'PASS'
    elif defect == 'nan': first['elapsed_seconds'] = float('nan')
    elif defect == 'zero': first['elapsed_seconds'] = 0
    elif defect == 'beyond_schedule': first['elapsed_seconds'] = data['max_seconds'] = 30.001; data['target_status'] = 'FAIL'
    elif defect == 'interrupted': data.update(records=[], target_status='NOT TESTED')
    elif defect == 'rounds_count': data['measured_rounds'] -= 1
    elif defect == 'target': data['target_seconds'] = 20
    with pytest.raises(ValueError):
        timing.classify(data, profile)


def write(folder, profile, slowest):
    (folder / timing.REPORTS[profile]).write_text(json.dumps(report(profile, slowest)))


@pytest.mark.parametrize('slowest,code', [(14.0, 1), (17.0, 0), (17.0, 2), (17.0, 137)])
def test_exit_code_must_match_the_report(tmp_path, slowest, code):
    write(tmp_path, 'standard', slowest)
    with pytest.raises(ValueError, match='exit code'):
        timing.main(['--profile', 'standard', '--directory', str(tmp_path), '--benchmark-exit', str(code)])
    assert not (tmp_path / 'timing-standard.json').exists()


def test_slow_result_is_reported_and_readiness_never_claims_a_pass(tmp_path, monkeypatch, capsys):
    summary = tmp_path / 'summary.md'
    monkeypatch.setenv('GITHUB_STEP_SUMMARY', str(summary))
    write(tmp_path, 'standard', 14.0)
    write(tmp_path, 'sustained', 16.225)
    timing.main(['--profile', 'standard', '--directory', str(tmp_path), '--benchmark-exit', '0'])
    timing.main(['--profile', 'sustained', '--directory', str(tmp_path), '--benchmark-exit', '1', '--readiness-template', str(TEMPLATE)])
    assert '::warning title=Shared-runner timing over target::' in capsys.readouterr().out
    assert 'WITHIN_TARGET' in summary.read_text() and '16.225 s' in summary.read_text()
    matrix = json.loads((tmp_path / 'readiness.json').read_text())
    row = next(r for r in matrix['rows'] if r['id'] == 'Monitoring soak')
    assert row['status'] == 'OPERATOR ACTION REQUIRED' and 'OVER_TARGET' in row['evidence'] and matrix['decision'] == 'NO-GO'
    with pytest.raises(FileExistsError):
        timing.main(['--profile', 'standard', '--directory', str(tmp_path), '--benchmark-exit', '0'])


def test_package_carries_slow_diagnostics_and_rejects_edited_ones(fixture):
    root, evidence, folder = fixture
    monitoring = evidence / 'monitoring'
    monitoring.mkdir()
    for profile, slowest in (('standard', 14.0), ('sustained', 16.225)):
        write(monitoring, profile, slowest)
        timing.main(['--profile', profile, '--directory', str(monitoring), '--benchmark-exit', '1' if slowest > 15 else '0'])
    manifest = pkg.assemble(root, evidence, folder / 'package', timing=monitoring)
    performance = manifest['performance_qualification']
    assert manifest['version'] == 'noc-140f-unqualified' and performance['status'] == 'NOT QUALIFIED'
    assert [row['timing'] for row in performance['shared_runner_diagnostics']] == ['WITHIN_TARGET', 'OVER_TARGET']
    stored = monitoring / 'timing-sustained.json'
    original = stored.read_text()
    stored.write_text(original.replace('OVER_TARGET', 'WITHIN_TARGET'))
    with pytest.raises(ValueError):
        pkg.assemble(root, evidence, folder / 'edited', timing=monitoring)
    stored.unlink()
    with pytest.raises(FileNotFoundError):
        pkg.assemble(root, evidence, folder / 'missing', timing=monitoring)
    stored.write_text(original)
    unscanned = report('standard')
    unscanned['backend'] = 'sha256:' + 'f' * 64
    (monitoring / 'benchmark.json').write_text(json.dumps(unscanned))
    (monitoring / 'timing-standard.json').unlink()
    timing.main(['--profile', 'standard', '--directory', str(monitoring), '--benchmark-exit', '0'])
    with pytest.raises(ValueError, match='image'):
        pkg.assemble(root, evidence, folder / 'unscanned', timing=monitoring)
    assert not any((folder / name).exists() for name in ('edited', 'missing', 'unscanned'))


def test_workflow_keeps_both_original_runs_and_the_dedicated_host_runs_the_same_ones(tmp_path):
    from qualification_runner import plan
    steps = yaml.safe_load((ROOT / '.github/workflows/ci.yml').read_text())['jobs']['host-package-acceptance']['steps']
    data = {'backend': {'image_id': 'B'}, 'postgres': {'image_id': 'P'}}
    host = plan(data, 'original', tmp_path)
    for profile, command in zip(('standard', 'sustained'), host):
        name = timing.REPORTS[profile]
        matching = [s for s in steps if f'pilot-performance-evidence/{name}' in s.get('run', '')]
        assert len(matching) == 1 and 'if' not in matching[0] and 'continue-on-error' not in matching[0]
        benchmark, check = [line for line in matching[0]['run'].splitlines() if line.startswith('python3')]
        flags = benchmark.split(name)[1].split('||')[0].split()
        assert flags == [f for f in command if f in ('--soak', '--require-target', '--support-load')]
        assert command[-1] == '--verify-source'
        assert check.startswith(f'python3 scripts/release/shared_runner_timing.py --profile {profile} ') and '||' not in check
