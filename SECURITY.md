# Security and privacy

This is a small private watchlist application, not an independently audited public
multi-tenant service. Do not expose its Python listener directly to the Internet.

## Boundaries

- No default password, account, private catalog or credentials ship in the repository.
- Password hashes use standard-library scrypt; sessions expire and remain server-side.
- Cookies default to Secure, HttpOnly and SameSite=Strict. HTTPS is supplied by a proxy.
- Writes require JSON, an authenticated session and a server-issued CSRF token.
- Configured origin/Host are enforced; forwarded headers are not implicitly trusted.
- Only fixed frontend assets are served. Runtime Markdown, lock files, source and docs
  are not static routes. File reads and writes are bounded and reject unsafe links.
- Unknown schemas and invalid operations fail without replacing existing catalog data.
- Revisions and retained operation IDs protect against stale/repeated app writes.
- Data and free-form note bodies are not put in logs, source control or static assets.

## Operational responsibilities

Run as an unprivileged user with access only to the dedicated catalog directory.
Keep backup files, environment values and exports outside the checkout/public hosting.
Keep a private backup of the complete catalog file; JSON exports omit the free Markdown body.
Restore only while the server is stopped and maintain restrictive file permissions.
Do not run multiple app processes with independent session stores behind one origin.

The process-wide request/thread budget and reverse-proxy connection limits matter:
the standard-library threaded server is not a hardened Internet edge. Enforce body,
connection and timeout limits at the reverse proxy too. Login throttling and sessions
reset on process restart; they do not replace perimeter controls or host security.

Offline browser caches are private data on the device, not end-to-end encryption.
Logout/revocation is not a guaranteed remote wipe. Contexts are organizational lists,
not authorization scopes for different people in the MVP.

## Reporting

Use the repository's private vulnerability-reporting feature if enabled. Do not put
passwords, hashes, session cookies, actual catalogs, personal notes or raw private
logs in a public issue. If private reporting is unavailable, report only a high-level
redacted description without exploitation details or personal data.
