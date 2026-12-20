#!/usr/bin/env bash
# Read-only readiness checks for the dedicated Linux sandbox host.
# This script does not install packages, start services, pull images, or change firewall rules.
set -euo pipefail

ENV_FILE="${1:-/etc/inginitron-sandbox.env}"
if [[ ! -r "$ENV_FILE" ]]; then
  echo "FAIL: environment file is not readable: $ENV_FILE" >&2
  exit 1
fi

# The environment file is an administrator-managed shell-style KEY=value file.
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

fail() { echo "FAIL: $1" >&2; exit 1; }
pass() { echo "PASS: $1"; }

[[ ${#INGINITRON_SANDBOX_HMAC_SECRET} -ge 32 ]] || fail "HMAC secret must contain at least 32 bytes."
[[ "$INGINITRON_SANDBOX_APPROVED_IMAGE" =~ ^[A-Za-z0-9][A-Za-z0-9._/:+-]{0,200}@sha256:[a-f0-9]{64}$ ]] || fail "Approved image must be a repository@sha256 digest reference."
[[ -n "${INGINITRON_SANDBOX_BIND_HOST:-}" ]] || fail "Private bind address is not configured."
[[ -n "${INGINITRON_SANDBOX_TLS_CERTFILE:-}" && -r "$INGINITRON_SANDBOX_TLS_CERTFILE" ]] || fail "TLS certificate is missing or unreadable."
[[ -n "${INGINITRON_SANDBOX_TLS_KEYFILE:-}" && -r "$INGINITRON_SANDBOX_TLS_KEYFILE" ]] || fail "TLS private key is missing or unreadable."
command -v openssl >/dev/null 2>&1 || fail "openssl is not installed."
openssl x509 -in "$INGINITRON_SANDBOX_TLS_CERTFILE" -noout >/dev/null 2>&1 || fail "TLS certificate cannot be parsed."
pass "HMAC, digest reference, and TLS files are configured."

uid="$(id -u)"
socket="/run/user/${uid}/docker.sock"
[[ -S "$socket" ]] || fail "Rootless Docker socket is missing: $socket"
export DOCKER_HOST="unix://${socket}"
docker info >/dev/null 2>&1 || fail "Cannot reach the rootless Docker daemon."
security_options="$(docker info --format '{{json .SecurityOptions}}' 2>/dev/null)"
grep -qi rootless <<<"$security_options" || fail "Docker daemon does not report rootless mode."
cgroup_version="$(docker info --format '{{.CgroupVersion}}' 2>/dev/null)"
[[ "$cgroup_version" == "2" ]] || fail "Docker must use cgroup v2 for the configured resource controls."
[[ -r /sys/fs/cgroup/cgroup.controllers ]] || fail "cgroup v2 controller list is unavailable."
controllers="$(cat /sys/fs/cgroup/cgroup.controllers)"
for controller in cpu memory pids; do
  grep -qw "$controller" <<<"$controllers" || fail "Required cgroup controller is unavailable: $controller"
done
pass "Rootless Docker daemon and cgroup v2 resource controllers are available."

repo_digests="$(docker image inspect "$INGINITRON_SANDBOX_APPROVED_IMAGE" --format '{{range .RepoDigests}}{{println .}}{{end}}' 2>/dev/null)" || fail "Approved sandbox image is not present locally."
grep -Fxq "$INGINITRON_SANDBOX_APPROVED_IMAGE" <<<"$repo_digests" || fail "Local image RepoDigests do not contain the exact approved digest."
pass "Exact approved sandbox image digest is present locally."

if command -v ip >/dev/null 2>&1; then
  ip -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fxq "$INGINITRON_SANDBOX_BIND_HOST" || fail "Configured bind address is not assigned to this host."
else
  fail "iproute2 is required to verify the private bind address."
fi
pass "Configured API bind address is assigned to this host."
echo "READY: host preflight checks passed. Firewall policy, VPN peer access, DNS/SAN match, and external reachability still require separate verification."
