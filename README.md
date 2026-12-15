# Què Veure

A private, mobile-first watchlist for films and series. The application source
is public; your catalog, credentials and viewing history are not.

**Working MVP:** a real authenticated Python API, persistent structured Markdown
catalog, per-list ordering, editable viewing status and opinions, reversible
archiving, Catalan/English UI, and an installable web shell with a browser-local
offline queue and explicit conflict review. No runtime package dependencies.

## Features

- Separate Solo, Together and Family contexts, with independent ordering.
- Grid and compact views; search, type/platform/status filters.
- Add/edit title, year, platform label, contexts, status, opinion, comment and source URL.
- Unknown, planned, watching, watched and dropped are distinct. Watched does not imply a rating.
- Archive/restore with confirmation and undo. No permanent-delete API.
- Same-origin authentication, CSRF, optimistic revisions and operation-id deduplication.
- Last confirmed catalog and unsent operations in IndexedDB. Reconnect in the foreground;
  review conflicts instead of silently overwriting another device's changes.
- Static-shell-only service worker: private API responses are never put in Cache Storage.
- Your dedicated `catalog.md` is canonical. No whole-vault mount, arbitrary note browser,
  automatic tracker, external metadata fetch, analytics, streaming login or LLM requirement.

Platform names are manually entered labels, **not verified availability**.
The included explicit demo seed uses invented titles, not an actual person's watchlist.

## Local development

Requires Linux/macOS, Python 3.11+ with scrypt support, and a modern secure-context
browser with IndexedDB and Web Locks. Node 22+ is only needed for frontend tests.
POSIX file locks are required. Windows native is not supported by this storage implementation;
use a Linux environment instead.

```sh
python3 -m app password-hash
```

This prompts without echo and outputs a scrypt configuration hash. Set that value
as `QUE_VEURE_PASSWORD_HASH` in your local shell or a private environment file.
Never commit it. The server refuses to start without a valid hash.

```sh
python3 -m app serve --data-dir ./runtime-data --host 127.0.0.1 --port 8080 --insecure-loopback
```

Open `http://127.0.0.1:8080`. Use the password you entered, not its hash.
`--insecure-loopback` is an explicit development-only HTTP cookie exception and
is refused for a non-loopback bind. Normal operation uses Secure cookies and HTTPS.

The catalog is initially empty. Optionally, before using it:

```sh
python3 -m app seed-demo --data-dir ./runtime-data
```

The seed command refuses to overwrite a populated catalog. No existing notes are
read automatically. Development data is ignored by Git.

## Notes/vault integration

The server reads **one dedicated directory chosen by the administrator**, containing
an application-owned `catalog.md`. That file stores a strict JSON object in
YAML-compatible Markdown frontmatter. Its free Markdown body is preserved but
never returned through the API. The browser receives only the catalog projection.

A single-file catalog is the MVP transaction boundary: atomic replacement is simpler
and safer than partially updating multiple title notes. There is no independent database
that can silently diverge. Generic validated JSON import/export supports future
reviewed migration; this release does not parse arbitrary existing Markdown lists
or claim a live two-way sync with them.

Only connect an approved dedicated notes subdirectory. Do not grant the service an
entire private vault. For direct manual editing, stop the server first, preserve
IDs/revisions and use the schema. Cooperating app writers use locks; an arbitrary
external editor or sync service cannot participate in its atomic transaction.
See [storage](docs/storage.md) and [security](SECURITY.md).

## Private deployment later

See [LXC/reverse-proxy deployment](docs/deployment.md). Deployment is intentionally
separate from publishing source. The built-in HTTP server is for a small private
installation behind a hardened HTTPS reverse proxy/VPN, **not direct Internet exposure**.
Sessions are process-local: use one application process, not multiple workers.

A Dockerfile is included as an alternative packaging route; an LXC can run Python
directly without Docker. The image tag is not a reproducible digest-pinned supply-chain
claim. Container build/runtime must be verified on the deployment host.

## Checks

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend*.mjs
node --check web/app.js
node --check web/storage.js
node --check web/sw.js
python3 scripts/check_publication.py
```

Tests use synthetic data in temporary directories. Browser end-to-end testing against
the actual local API is still required alongside these tests; passing units alone is
not evidence of iPhone installation, background sync or production deployment.

## Offline and privacy limitations

Browser storage is not encrypted by this app and is not a backup. A person with access
to an unlocked browser may read its cached catalog. Revoking a server session cannot
remotely erase a disconnected device. The queue is stored in this browser; storage
pressure or clearing website data can remove it. Sync happens on foreground reconnect,
not on a promise of background execution on every mobile browser.

Logout asks for confirmation, closes the server session and clears private local state.
Do not share a browser before clearing its website data if that cleanup reports failure.
The MVP has one library identity; contexts are not separate security principals.
Independent household accounts, finer permissions and legacy-note migration are future work.

## License

MIT. All bundled demonstration content is fictional.
