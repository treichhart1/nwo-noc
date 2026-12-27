"""Encrypted source evidence with keyed per-read source/row identity checks."""
import hmac
import json
from app.signup import crypto


def digest(row,payload):
    domain=f'powercode-observation-v1:{row.source_key}:{row.kind}:{row.external_id}'
    return crypto.digest(domain,json.dumps(payload,sort_keys=True,separators=(',',':'),allow_nan=False))


def read(row):
    try:
        payload=crypto.unseal(row,row.pii_ciphertext)
        if not isinstance(payload,dict) or not hmac.compare_digest(digest(row,payload),row.digest):
            raise ValueError()
        return payload
    except (ValueError,TypeError,UnicodeError,OSError):
        raise ValueError('Powercode evidence unavailable; verify source identity and private key custody') from None
