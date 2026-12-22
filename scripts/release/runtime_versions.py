"""Version-specific runtime contracts; unknown Compose majors fail closed."""
import re


def parse_version(text):
    match=re.fullmatch(r'v?(\d+)\.(\d+)(?:\.(\d+))?(?:[-+][A-Za-z0-9][A-Za-z0-9.+~:-]*)?',text or '')
    return tuple(int(v or 0) for v in match.groups()) if match else None


def supported_compose(version):
    # v5.8.1: official release checksum + actual config/up --wait/ps/exec/
    # restart/persistent-row/stop/down acceptance retained in NOC140F evidence.
    return bool(version and ((version[0]==2 and version>=(2,24,0)) or version==(5,8,1)))
