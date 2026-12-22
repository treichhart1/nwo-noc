#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ $# = 0 ]]; then
  if ! ( : </dev/tty ) 2>/dev/null; then
    echo 'Controlling terminal required; run sudo bash install.sh directly in an interactive SSH terminal (ssh -t).' >&2
    exit 2
  fi
  if ! command -v python3 >/dev/null 2>&1 || ! command -v git >/dev/null 2>&1; then
    [[ -t 0 && $(id -u) = 0 ]] || { echo 'Interactive root terminal required to prepare isolated Ubuntu prerequisites.' >&2; exit 2; }
    read -r -p 'Type BOOTSTRAP ISOLATED LAB to install missing Ubuntu prerequisites: ' NOC_BOOTSTRAP_CONFIRMATION
    [[ $NOC_BOOTSTRAP_CONFIRMATION = 'BOOTSTRAP ISOLATED LAB' ]] || exit 2
    bash "$ROOT/scripts/release/bootstrap-ubuntu.sh"
    export NOC_GUIDED_BOOTSTRAPPED=1
  fi
  exec python3 "$ROOT/scripts/host/guided_install.py"
fi
exec python3 "$ROOT/scripts/host/manager.py" install "$@"
