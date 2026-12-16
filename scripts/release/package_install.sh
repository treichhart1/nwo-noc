#!/usr/bin/env bash
# Controlled-test archive entry. Existing installer owns every application change.
set -Eeuo pipefail
umask 077
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$ROOT"
[[ $(id -u) = 0 && -t 0 ]] || { echo 'Run sudo bash install.sh from a reviewed package in an interactive terminal.' >&2; exit 2; }
if ! ( : </dev/tty ) 2>/dev/null; then
  echo 'Controlling terminal required; run sudo bash install.sh directly in an interactive SSH terminal (ssh -t).' >&2
  exit 2
fi
sha256sum -c CONTENTS.sha256
for NOC_PATH in /opt/nwo-noc /etc/nwo-noc /var/lib/nwo-noc; do
  [[ ! -e $NOC_PATH && ! -L $NOC_PATH ]] || { echo 'Existing NOC data retained. Use the approved upgrade/recovery procedure.' >&2; exit 2; }
done
if ! command -v git >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
  read -r -p 'Type BOOTSTRAP ISOLATED LAB to install missing Ubuntu prerequisites: ' NOC_CONFIRM
  [[ $NOC_CONFIRM = 'BOOTSTRAP ISOLATED LAB' ]] || exit 2
  bash bootstrap-ubuntu.sh
  export NOC_GUIDED_BOOTSTRAPPED=1
fi
NOC_IDS=$(python3 - <<'PY'
import json,re
d=json.load(open('CANDIDATE.json'))
if d.get('purpose')!='controlled-test candidate' or d.get('production_authorized') is not False:
    raise SystemExit('Controlled-test candidate manifest required')
if not all(re.fullmatch('[0-9a-f]{40}',str(d.get(k,''))) for k in ('commit','tree')):
    raise SystemExit('Exact source commit and tree required')
print(d['commit'],d['tree'])
PY
)
read -r NOC_COMMIT NOC_TREE <<< "$NOC_IDS"
NOC_SOURCE="$ROOT/source-$NOC_COMMIT"
[[ ! -L $NOC_SOURCE ]] || { echo 'Symlink checkout refused; preserve existing files.' >&2; exit 2; }
if [[ ! -e $NOC_SOURCE ]]; then
  git -c protocol.file.allow=always clone --no-checkout "$ROOT/source.bundle" "$NOC_SOURCE"
  git -C "$NOC_SOURCE" checkout --detach "$NOC_COMMIT"
fi
[[ $(git -C "$NOC_SOURCE" rev-parse HEAD) = "$NOC_COMMIT" ]]
[[ $(git -C "$NOC_SOURCE" rev-parse 'HEAD^{tree}') = "$NOC_TREE" ]]
[[ -z $(git -C "$NOC_SOURCE" status --porcelain --untracked-files=all) ]] || { echo 'Dirty checkout retained; installation stopped.' >&2; exit 2; }
exec bash "$NOC_SOURCE/install.sh"
