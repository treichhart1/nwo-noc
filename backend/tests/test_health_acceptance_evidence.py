"""Failed browser/startup evidence remains private; generated keys do not."""
import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('health_acceptance',Path(__file__).resolve().parents[2]/'scripts/customer_health/acceptance.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def test_failed_acceptance_retains_private_log_without_key(tmp_path):
    runtime=module.prepare_output(tmp_path/'out')
    (runtime/'application.log').write_text('synthetic startup failure')
    (runtime/'key').write_text('synthetic key')
    module.finish_private(runtime,False)
    assert (runtime/'application.log').read_text()=='synthetic startup failure'
    assert not (runtime/'key').exists() and runtime.stat().st_mode&0o777==0o700


def test_successful_acceptance_removes_private_runtime(tmp_path):
    runtime=module.prepare_output(tmp_path/'out')
    module.finish_private(runtime,True)
    assert not runtime.exists()


def test_existing_failed_acceptance_cannot_be_overwritten(tmp_path):
    output=tmp_path/'out';runtime=module.prepare_output(output)
    (runtime/'application.log').write_text('retained')
    with pytest.raises(FileExistsError):module.prepare_output(output)
    assert (runtime/'application.log').read_text()=='retained'
