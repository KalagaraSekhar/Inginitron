# INGINITRON Private Sandbox Host

This is a separate execution service for a dedicated sandbox VPS. It is NOT
included in the Railway API process and must not be publicly exposed.

## Security model

- Railway sends a sanitized `tar.gz` snapshot to `POST /v1/runs`.
- Requests are authenticated with HMAC-SHA256 over method, path, timestamp,
  unique nonce, body digest and execution limits.
- Timestamp skew is limited to 60 seconds.
- Nonces are persisted in a local SQLite database to reject replayed requests
  across service restarts.
- Archive extraction rejects traversal, links, special files, secrets, duplicate
  paths, more than 5,000 files, and more than 250 MB expanded data.
- Compressed upload size is capped at 50 MB.
- The host selects its own digest-pinned image; the client cannot select it.
- The existing Docker runner enforces network-none, read-only root/workspace,
  dropped capabilities, no-new-privileges, non-root UID, resource limits,
  daemon-side timeout cleanup, and bounded output.
- One Uvicorn worker is required because the concurrency semaphore is in-process.
- The service uses a rootless Docker daemon owned by `inginitron-sandbox`; it
  does not join the rootful `docker` group. Do not place this service on the
  Railway host or a general-purpose application server.

## Host prerequisites

1. A dedicated, patched Linux VPS/VM with Docker Engine.
2. A private WireGuard or Tailscale network between Railway egress and this VPS.
   Confirm the selected overlay/VPN approach is supported by the Railway runtime;
   do not assume a tunnel can be created without validating that capability.
   Bind the API to the private tunnel interface only.
3. NTP-synchronized host time; request signatures are rejected outside a 60-second clock-skew window.
4. A TLS certificate/key pair whose certificate SAN matches the private DNS name used by Railway.
5. A prebuilt sandbox image pulled by an administrator and referenced by its
   immutable `repository@sha256:<64-hex-digest>` value.
6. A dedicated OS account `inginitron-sandbox`, rootless Docker installed for
   that account, and write access only to `/var/lib/inginitron-sandbox`. Do not
   add the account to the rootful `docker` group.
7. Python dependencies from the repository's pinned `requirements.txt`.
8. Start the account's rootless Docker user service and enable lingering so its
   daemon remains available to the system service:
   `sudo loginctl enable-linger inginitron-sandbox`, then enable the user's
   `docker.service` with `systemctl --user` in that account's session.

Do not expose port 8765 to the public internet. Firewall it to the private
overlay network and the intended Railway-side private peer. Uvicorn serves
HTTPS directly and requires the installed certificate/key pair.

## Host setup (manual, after separate approval)

The following is an installation guide, not an instruction to execute now.

- Install the repository checkout under `/opt/inginitron/current`.
- Create `/opt/inginitron/venv` and install the repository requirements.
- Create `/var/lib/inginitron-sandbox/tmp` and `/var/lib/inginitron-sandbox/home` owned by `inginitron-sandbox`. The service sets `TMPDIR` there; do not enable systemd `PrivateTmp`, because the Docker daemon must see bind-mount source paths.
- Run `bash sandbox_host/preflight.sh /etc/inginitron-sandbox.env` as the service account after configuring the rootless daemon and pre-pulling the digest-pinned image. This read-only check also verifies cgroup v2 and the CPU, memory, and PID controllers; it does not install, start, pull, or change firewall resources. Follow with a controlled test execution to confirm the daemon actually enforces the requested limits.
- Configure `/etc/inginitron-sandbox.env` using `host.env.example`; install TLS certificate/key files under `/etc/inginitron-sandbox/tls` and grant the service account read access to the key.
- Keep `/etc/inginitron-sandbox.env` administrator-owned and readable only by
  root and the sandbox service account; never print or commit its contents.
- Generate a random HMAC secret of at least 32 bytes. Put the same secret in
  the Railway variable `SANDBOX_REMOTE_HMAC_SECRET`; put it in the host variable
  `INGINITRON_SANDBOX_HMAC_SECRET`. Do not put it in source control.
- Set `INGINITRON_SANDBOX_APPROVED_IMAGE` to the exact digest-pinned image
  reference, and ensure that exact image is already present locally.
- Configure private DNS, a trusted TLS certificate, and firewall rules before starting.
- Install `inginitron-sandbox.service`, then enable/start it only after reviewing
  host hardening, firewall rules, secret storage and image provenance.

Example service commands (do not run until approved):

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now inginitron-sandbox
sudo systemctl status inginitron-sandbox
```

## Railway configuration (not performed)

Set only after the host is deployed and reachable over the private network:

- `SANDBOX_BACKEND=remote`
- `SANDBOX_REMOTE_URL=https://<private-hostname>:8765`
- `SANDBOX_REMOTE_HMAC_SECRET=<same random secret>`

Set `APP_ENV=production`. The application deliberately refuses to fall back to
local Docker execution in production. Missing remote configuration fails closed.

## API contract

`POST /v1/runs` accepts `application/gzip` and the signed `X-INGINITRON-*`
headers. The host chooses its image and returns status, return code, bounded
stdout/stderr and a short message. `GET /healthz` returns a minimal liveness
response and reveals no Docker or configuration details.

## Important limitations before production use

- This package does not create a private network, VPS, TLS certificate, firewall
  rule, image, secret, Railway variable, or deployment.
- A single Uvicorn worker is required for the current in-process capacity gate.
- The host API has authority over the service account's rootless Docker daemon.
  Host compromise is still high impact; keep the host dedicated and the service
  private. Rootless mode reduces, but does not eliminate, host risk.
- The client now streams the response and enforces a 64 KiB response-body cap
  before JSON parsing. Archive extraction runs in a worker thread rather than
  blocking the FastAPI event loop.
- HMAC is service authentication, not user authorization. User/project ownership
  remains enforced by the Railway API before it creates a snapshot.
- A request that times out at the Railway client may still be running on the
  host until the host-side timeout fires. The host always enforces its own
  bounded timeout and cleans up its container.
- Add distributed per-user quotas and persistent execution audit records before
  enabling broad public usage. The present semaphore is a global host limit.
