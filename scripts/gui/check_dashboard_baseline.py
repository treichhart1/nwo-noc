"""Verify approved NOC-137A files without requiring history in shallow CI checkouts."""
import hashlib
from pathlib import Path
BASELINE="861cdde143bc77dbce66c5ec79e7e3b6a7600a69"
EXPECTED={'Overview.tsx': 'f075862910a03e71052dbb187dc816400eeb6788e3a0e492f9f991632a33f082', 'NetworkCanvas.tsx': '3fe33043a1705a7f8b440993831edf04b690f76476536e410264461eaaefc102', 'dashboardEvidence.ts': '2f5395544fa25dc7c333c5f9cf324e4a76567b76adcdd070fb32fb9fc46a8103', 'dashboard.css': 'b14d1b9e10a8329a2f934be78b93e7d0dad9bf156f1ffb9bfad68bbc87a62b0d', 'workspace.css': '1338ee0973832338b7245c59e7865a198f0e3f277c7cdfa71292d5d95272c808', 'preferences.ts': 'e8a6b908ea2ad170e205592060fcf52bacd918dac12ffc8e9df42c49b78f6d97'}
ROOT=Path(__file__).resolve().parents[2]
for name, expected in EXPECTED.items():
    actual=hashlib.sha256((ROOT/'frontend/src/ui'/name).read_bytes()).hexdigest()
    if actual!=expected:
        raise SystemExit('Approved dashboard changed: '+name)
print('Approved dashboard source contracts: 6 unchanged files; baseline '+BASELINE)
