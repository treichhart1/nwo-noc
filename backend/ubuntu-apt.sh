#!/usr/bin/env bash
# Verified official Ubuntu transport; original host sources/certificates are retained.
set -Eeuo pipefail

noc_https_sources() {
  sed -E 's#http://((([a-z0-9-]+\.)?archive|security)\.ubuntu\.com)/ubuntu#https://\1/ubuntu#g' "$1" > "$2"
}

# Complete verified downloads before invoking dpkg. Retry only retrieval failures,
# never maintainer-script, signature, hash, dependency or configuration failures.
noc_apt_download() {
  local attempt status log=$1; shift
  for attempt in 1 2 3; do
    if DEBIAN_FRONTEND=noninteractive "${apt[@]}" --download-only "$@" > "$log" 2>&1; then
      cat "$log"; return 0
    else status=$?; fi
    cat "$log"
    if [[ $attempt = 3 ]] || grep -Eqi 'NO_PUBKEY|not signed|Hash Sum mismatch|hash mismatch|certificate verification failed|does not have a Release file' "$log" ||
       ! grep -Eqi 'Failed to fetch.*(404|429|50[234]|Connection|connection|Temporary failure|timed out)|Temporary failure resolving' "$log"; then
      return "$status"
    fi
    echo "[packages] Verified download attempt $attempt failed; refresh signed metadata before bounded retry" >&2
    sleep "$((attempt * 2))"
    # Do not reuse conditional index responses after an advertised package404.
    # Only this operation's private list cache is reset, not the host's lists.
    rm -f -- "$work/lists/"*InRelease "$work/lists/"*Packages*
    "${apt[@]}" update || return $?
  done
}

noc_ubuntu_packages() {
  local mode=${1:-}; shift || true
  case "$mode" in update|install|upgrade-install) ;; *) echo 'Supported Ubuntu package operation required.' >&2; return 2;; esac
  source /etc/os-release
  [[ $ID = ubuntu && $VERSION_ID = 24.04 && $(id -u) = 0 ]] || { echo 'Ubuntu 24.04 root package preparation required.' >&2; return 2; }
  local package
  for package in "$@"; do
    [[ $package =~ ^[a-zA-Z0-9][a-zA-Z0-9.+:-]*$ ]] || { echo 'Invalid reviewed package name.' >&2; return 2; }
  done
  umask 077
  # Minimal official base images need the CA package first. APT's existing signed
  # metadata and package-hash verification remain mandatory for this bootstrap.
  if [[ ! -s /etc/ssl/certs/ca-certificates.crt ]]; then
    apt-get -o APT::Update::Error-Mode=any update
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ca-certificates
  fi
  [[ -s /etc/ssl/certs/ca-certificates.crt ]] || { echo 'Trusted CA bundle unavailable; TLS verification cannot proceed.' >&2; return 2; }
  local work
  work=$(mktemp -d /tmp/noc-apt.XXXXXXXX)
  # The trap expands the fixed created path now, never an unset/later variable.
  trap "NOC_APT_EXIT=\$?; if [[ \$NOC_APT_EXIT = 0 ]]; then rm -rf -- '$work'; else echo 'APT failed; original configuration retained, private transport files: $work' >&2; fi" EXIT
  mkdir -m 700 "$work/sources.list.d"
  # APT's mirror+file method must read/write its auxiliary mirror list as _apt.
  # Permit traversal only; source copies and diagnostics stay root-only0600/0700.
  chmod 711 "$work"
  mkdir -m 755 "$work/lists"
  install -d -o _apt -g root -m 700 "$work/lists/partial" "$work/lists/auxfiles"
  if [[ -f /etc/apt/sources.list ]]; then noc_https_sources /etc/apt/sources.list "$work/sources.list"; else : > "$work/sources.list"; fi
  local file
  for file in /etc/apt/sources.list.d/*.sources /etc/apt/sources.list.d/*.list; do
    [[ -f $file ]] || continue
    noc_https_sources "$file" "$work/sources.list.d/${file##*/}"
  done
  local -a apt=(apt-get -o APT::Update::Error-Mode=any
    -o Acquire::Retries=2
    -o Acquire::https::Verify-Peer=true -o Acquire::https::Verify-Host=true
    -o Acquire::https::No-Cache=true
    -o "Dir::State::lists=$work/lists"
    -o "Dir::Etc::sourcelist=$work/sources.list" -o "Dir::Etc::sourceparts=$work/sources.list.d")
  echo '[packages] Refresh signed metadata using verified official HTTPS transport'
  "${apt[@]}" update
  if [[ $mode = upgrade-install ]]; then
    noc_apt_download "$work/upgrade-download.log" upgrade -y --no-install-recommends
    DEBIAN_FRONTEND=noninteractive "${apt[@]}" --no-download upgrade -y --no-install-recommends
  fi
  if [[ $mode != update && $# != 0 ]]; then
    noc_apt_download "$work/install-download.log" install -y --no-install-recommends "$@"
    DEBIAN_FRONTEND=noninteractive "${apt[@]}" --no-download install -y --no-install-recommends "$@"
  fi
}

if [[ ${BASH_SOURCE[0]} = "$0" ]]; then noc_ubuntu_packages "$@"; fi
