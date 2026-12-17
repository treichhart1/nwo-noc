"""A failed release gate must retain browser evidence without approving release."""
from pathlib import Path
import yaml


def test_failed_release_dependencies_do_not_skip_evidence_checkout():
    root=Path(__file__).resolve().parents[2]
    workflow=yaml.safe_load((root/'.github/workflows/ci.yml').read_text())
    job=next(j for j in workflow['jobs'].values() if j.get('name')=='RF offline release acceptance')
    gate=job['steps'][0]
    assert 'exit 1' in gate['run'] and not gate.get('continue-on-error')
    checkout=next(s for s in job['steps'] if s.get('uses','').startswith('actions/checkout@'))
    assert checkout['if']=='always()'
    gallery=next(s for s in job['steps'] if s.get('name')=='Validate all requested views and build HTML gallery and ZIP')
    assert gallery['if']=='always()' and 'scripts/gui/test_package.py' in gallery['run']
