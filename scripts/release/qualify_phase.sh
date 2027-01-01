#!/usr/bin/env bash
# One qualification phase on a disposable test machine: scan, record inputs, check the host, then run.
# It only chains the existing reviewed tools. Without --execute it stops after the checks and the plan.
set -Eeuo pipefail
usage() { echo 'Usage: AUTH_REFERENCE=... LEASE_EXPIRES_AT=YYYY-MM-DDTHH:MM:SSZ qualify_phase.sh original|combined|six-hour [--execute]  (QUALIFICATION_DEVICES=500 selects the separate 500-device class)' >&2; exit 2; }
phase=${1:-}; mode=${2:-}
case "$phase" in original|combined|six-hour) ;; *) usage;; esac
case "$mode" in ''|--execute) ;; *) usage;; esac
[[ -n ${AUTH_REFERENCE:-} && -n ${LEASE_EXPIRES_AT:-} ]] || usage
devices=${QUALIFICATION_DEVICES:-1000}
case "$devices" in 500|1000) ;; *) usage;; esac
root=${NOC_QUALIFICATION_ROOT:-/srv/noc-qualification}
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
[[ -z $(git status --porcelain) ]] || { echo 'The source is not clean. Nothing was run.' >&2; exit 2; }
umask 077
backend=$(docker image inspect --format '{{.Id}}' "${BACKEND_IMAGE:-noc143-backend:test}")
postgres=$(docker image inspect --format '{{.Id}}' "${POSTGRES_IMAGE:-noc143-postgres:test}")
attempt="$root/attempts/$(date -u +%Y%m%dT%H%M%SZ)-$phase"
mkdir -p "$root/evidence" "$root/attempts"; mkdir "$attempt"
echo "Attempt: $attempt ($devices devices)"
python3 scripts/release/image_security.py --require-no-high --output "$attempt/security" "$backend" "$postgres"
python3 scripts/release/image_sbom.py "$attempt/security" > /dev/null
python3 scripts/release/build_provenance.py "$attempt/security"
python3 scripts/release/qualification_runner.py prepare --customers 1000 --devices "$devices" --backend "$backend" --postgres "$postgres" \
  --security "$attempt/security" --authorization-reference "$AUTH_REFERENCE" --lease-expires-at "$LEASE_EXPIRES_AT" --inputs "$attempt/inputs.json"
python3 scripts/release/qualification_preflight.py --inputs "$attempt/inputs.json" --evidence "$root/evidence" --phase "$phase" \
  --probe-runtime --output "$attempt/preflight.json"
[[ -n $mode ]] || echo 'Host check passed. Plan only; add --execute to run it.'
exec python3 scripts/release/qualification_runner.py run --inputs "$attempt/inputs.json" --evidence "$root/evidence" --phase "$phase" $mode
