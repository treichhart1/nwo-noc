"""Supplemental workflows must meet the same immutable-action policy."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
from check_supply_chain import workflow_actions


def test_additional_workflow_cannot_bypass_immutable_action_check(tmp_path):
    folder=tmp_path/'.github/workflows';folder.mkdir(parents=True)
    pinned='actions/checkout@'+'a'*40
    (folder/'ci.yml').write_text('steps:\n  - uses: '+pinned+'\n')
    extra=folder/'qualification.yaml';extra.write_text('steps:\n  - uses: actions/download-artifact@v4\n')
    with pytest.raises(ValueError,match='every workflow'):workflow_actions(tmp_path)
    extra.write_text('steps:\n  - uses: actions/download-artifact@'+'b'*40+'\n')
    assert len(workflow_actions(tmp_path))==2
    (folder/'ci.yml').unlink()
    with pytest.raises(ValueError,match='Original CI'):workflow_actions(tmp_path)
