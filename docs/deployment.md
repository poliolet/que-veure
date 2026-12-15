# Private deployment on an LXC (future operation)

These are preparation instructions, not a claim that a host/container was provisioned.
Use an unprivileged LXC with a maintained distribution and Python 3.11+ including
scrypt support. No Docker nesting is necessary for the native route. Keep the app
behind the existing private network/VPN and a trusted HTTPS reverse proxy.

## Filesystem and identity

- Application source: `/opt/que-veure`, read-only to the service account.
- Private data: `/var/lib/que-veure`, service-owned mode0700; generated files0600.
- Private environment: `/etc/que-veure/environment`, root-owned mode0600, not in Git.
- Dedicated non-login service user, e.g. `watchlist`.
- Never bind-mount an entire notes vault. Initially use empty or invented data.

Generate the hash interactively with `python3 -m app password-hash`. Store it in
`QUE_VEURE_PASSWORD_HASH` without putting the password in arguments or shell history.
Set `QUE_VEURE_ORIGIN=https://watchlist.internal.example` to the actual trusted origin;
this reserved example name is not a configured DNS record or certificate.

An illustrative systemd unit is supplied in `que-veure.service.example`. Review user,
paths, Python version and hardening against the actual container. Run one app process.
Do not copy an environment file or runtime catalog into a public image/repository.

## Reverse proxy

The listener stays loopback-only by default. Terminate trusted HTTPS at the proxy,
preserve the intended Host header and forward to `127.0.0.1:8080`. Configure request
body limits (at least 128 KiB to allow a full supported reorder), connection limits and timeouts. Do not add a
wildcard CORS policy or disable Secure cookies to make a misconfigured proxy work.
Use a trusted private-network certificate route; certificate/DNS changes require
separate operational review. Do not automatically open router/public ports.

## Acceptance on the actual device

1. Unauthenticated catalog request returns401; static app loads without private data.
2. Login sets secure cookies, a real operation persists in the dedicated catalog,
   another browser can read it, and restart preserves the catalog (sessions reset).
3. Add, reorder in two contexts, edit status/opinion, archive and restore succeed.
4. Install from the mobile browser; reload offline and review an unsent local change.
5. Reconnect in the foreground; stale edits produce a reviewable conflict, not a
   silent overwrite. Verify logout clears local private state.
6. Requests for data/source/dotfiles and path traversal fail; host/origin/CSRF checks
   remain enabled. The service cannot read any unrelated note directory.
7. Back up the entire `catalog.md` privately, stop the service and test a restore.

A browser shell installed on the Home Screen does not prove any of these operations.
No physical iPhone, actual LXC, TLS/VPN route, Docker runtime or real vault migration
is certified merely because local unit tests pass.

## Optional image route

```sh
docker build -t que-veure:local .
```

Mount only a dedicated data volume writable by UID/GID10001 and supply the hash and
actual HTTPS origin as private environment configuration. Publish the listener only
to the trusted proxy/network, never directly to the Internet. The image refuses
startup without a hash. Build/runtime acceptance belongs to the deployment host;
it is not replaced by a Dockerfile existing in the repository.
