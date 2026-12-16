#!/usr/bin/env bash
# Verified official Ubuntu transport; original host sources/certificates are retained.
set -Eeuo pipefail

noc_https_sources() {
  sed -E 's#http://((([a-z0-9-]+\.)?archive|security)\.ubuntu\.com)/ubuntu#https://\1/ubuntu#g' "$1" > "$2"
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
  if [[ -f /etc/apt/sources.list ]]; then noc_https_sources /etc/apt/sources.list "$work/sources.list"; else : > "$work/sources.list"; fi
  local file
  for file in /etc/apt/sources.list.d/*.sources /etc/apt/sources.list.d/*.list; do
    [[ -f $file ]] || continue
    noc_https_sources "$file" "$work/sources.list.d/${file##*/}"
  done
  local -a apt=(apt-get -o APT::Update::Error-Mode=any
    -o Acquire::https::Verify-Peer=true -o Acquire::https::Verify-Host=true
    -o Acquire::https::No-Cache=true
    -o "Dir::Etc::sourcelist=$work/sources.list" -o "Dir::Etc::sourceparts=$work/sources.list.d")
  echo '[packages] Refresh signed metadata using verified official HTTPS transport'
  "${apt[@]}" update
  [[ $mode != upgrade-install ]] || DEBIAN_FRONTEND=noninteractive "${apt[@]}" upgrade -y --no-install-recommends
  if [[ $mode != update && $# != 0 ]]; then
    DEBIAN_FRONTEND=noninteractive "${apt[@]}" install -y --no-install-recommends "$@"
  fi
}

if [[ ${BASH_SOURCE[0]} = "$0" ]]; then noc_ubuntu_packages "$@"; fi
