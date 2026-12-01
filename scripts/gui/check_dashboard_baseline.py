"""Fail if the approved NOC-137A dashboard design was changed by the rollout."""
import subprocess
from pathlib import Path
BASE='861cdde143bc77dbce66c5ec79e7e3b6a7600a69'
ROOT=Path(__file__).resolve().parents[2]
for name in ['Overview.tsx','NetworkCanvas.tsx','dashboardEvidence.ts','dashboard.css','workspace.css','preferences.ts']:
    relative='frontend/src/ui/'+name
    expected=subprocess.check_output(['git','show',BASE+':'+relative],cwd=ROOT)
    if (ROOT/relative).read_bytes()!=expected:
        raise SystemExit('Approved dashboard changed: '+relative)
print('Approved dashboard source contracts: 6 unchanged files')
