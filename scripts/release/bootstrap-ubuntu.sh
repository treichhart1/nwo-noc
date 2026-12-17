#!/usr/bin/env bash
# Run as root only on a fresh disposable Ubuntu 24.04 machine.
set -Eeuo pipefail
source /etc/os-release
[[ $ID = ubuntu && $VERSION_ID = 24.04 ]] || { echo 'Only Ubuntu 24.04 supported' >&2; exit 2; }
[[ $(id -u) = 0 ]] || { echo 'Run bootstrap with sudo on the disposable host' >&2; exit 2; }
trap 'echo "Dependency installation failed. Check Ubuntu repository access and apt logs." >&2' ERR
DOCKER_PACKAGES=()
NOC_NEW_DOCKER_ENGINE=0
if command -v docker >/dev/null 2>&1; then
  # Never replace an existing official Docker engine/plugin with Ubuntu packages.
  docker --host=unix:///var/run/docker.sock version --format '{{.Server.Version}}' >/dev/null
  docker compose version --short >/dev/null || { echo 'Existing Docker retained; approved Compose plugin required.' >&2; exit 2; }
  if ! docker buildx version >/dev/null 2>&1; then
    if [[ $(dpkg-query -W -f='${Status}' docker-ce-cli 2>/dev/null) = 'install ok installed' ]]; then
      DOCKER_PACKAGES=(docker-buildx-plugin)
    elif [[ $(dpkg-query -W -f='${Status}' docker.io 2>/dev/null) = 'install ok installed' ]]; then
      DOCKER_PACKAGES=(docker-buildx)
    else
      echo 'Existing custom Docker retained; its approved Buildx plugin is required. No engine replacement attempted.' >&2
      exit 2
    fi
  fi
else
  DOCKER_PACKAGES=(docker.io docker-compose-v2 docker-buildx)
  NOC_NEW_DOCKER_ENGINE=1
fi
NOC_BOOTSTRAP_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
NOC_APT_HELPER="$NOC_BOOTSTRAP_DIR/ubuntu-apt.sh"
[[ -f $NOC_APT_HELPER ]] || NOC_APT_HELPER="$NOC_BOOTSTRAP_DIR/../../backend/ubuntu-apt.sh"
bash "$NOC_APT_HELPER" install ca-certificates git python3.12 python3-yaml openssl age logrotate "${DOCKER_PACKAGES[@]}"
if [[ $NOC_NEW_DOCKER_ENGINE = 1 && ${NOC_BOOTSTRAP_CONTAINER:-0} != 1 ]]; then systemctl enable --now docker; fi
docker --version
docker compose version
docker buildx version
python3 --version
python3 -c "import yaml; assert yaml.safe_load('ready: true')['ready'] is True"
age --version
openssl version
