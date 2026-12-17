"""Authenticated encrypted transport for isolated-test failure output only."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess

ROOT=Path(__file__).resolve().parents[2]


def retain(folder,private_folder,stdout,stderr):
    folder=Path(folder);private_folder=Path(private_folder)
    private_folder.mkdir(mode=0o700,exist_ok=True)
    if private_folder.is_symlink() or private_folder.stat().st_uid!=os.geteuid() or stat.S_IMODE(private_folder.stat().st_mode)!=0o700:
        raise ValueError('Private same-owner0700 command diagnostics directory required')
    token=secrets.token_hex(8)
    raw=private_folder/('command-'+token+'.log')
    with os.fdopen(os.open(raw,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as stream:
        stream.write(b'STDOUT\n'+(stdout or b'')+b'\nSTDERR\n'+(stderr or b''))
    if raw.stat().st_size>64*1024**2:raise ValueError('Private command output exceeds diagnostic transport limit')
    recipient=ROOT/'docs/release/NOC-140F/DIAGNOSTIC-RECIPIENT.pem'
    encrypted=folder/('private-command-'+token+'.cms')
    subprocess.run(['openssl','cms','-encrypt','-binary','-aes-256-gcm','-outform','DER',
                    '-in',str(raw),'-out',str(encrypted),str(recipient)],check=True,capture_output=True,timeout=60)
    report={'encryption':'CMS AES-256-GCM','ciphertext':encrypted.name,
            'ciphertext_sha256':hashlib.sha256(encrypted.read_bytes()).hexdigest(),
            'recipient_sha256':hashlib.sha256(recipient.read_bytes()).hexdigest(),
            'raw_output_public':False,'private_key_on_runner':False}
    (folder/('private-command-'+token+'.json')).write_text(json.dumps(report,indent=2)+'\n')
    return report
