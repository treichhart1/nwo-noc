"""Real shell guard execution without database/service access."""
import gzip
import os
from pathlib import Path
import subprocess
import pytest


@pytest.mark.parametrize('target,force,count',[('nwo_noc','','3'),('restore_fixture','YES','3'),('restore_fixture','','3'),('restore_fixture','','')])
def test_legacy_restore_never_overwrites_live_or_nonempty_data(tmp_path,target,force,count):
    root=Path(__file__).resolve().parents[2];scripts=tmp_path/'scripts';scripts.mkdir()
    script=scripts/'restore.sh';script.write_bytes((root/'scripts/restore.sh').read_bytes())
    (tmp_path/'.env').write_text('POSTGRES_USER=synthetic\nPOSTGRES_DB='+target+'\n')
    file=tmp_path/'fixture.sql.gz';file.write_bytes(gzip.compress(b'SELECT 1;'))
    bin=tmp_path/'bin';bin.mkdir();log=tmp_path/'calls'
    docker=bin/'docker';docker.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$TEST_LOG"\nprintf "%s\\n" "$TEST_COUNT"\n');docker.chmod(0o700)
    env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'],TEST_LOG=str(log),FORCE_RESTORE=force,TEST_COUNT=count)
    result=subprocess.run(['bash',str(script),str(file)],env=env,capture_output=True,text=True)
    assert result.returncode==2
    assert 'down -v' not in result.stdout+result.stderr
    if log.exists():assert 'ON_ERROR_STOP' not in log.read_text()
