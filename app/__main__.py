"""Administrative CLI. Only explicit commands seed or import catalog records."""
import argparse
import getpass
import json
import os
import stat
import sys
import uuid

from .auth import hash_password
from .server import make_server
from .store import MAX_BYTES, Store, StoreError, empty_catalog, parse_json, require, projection


def demo_catalog():
    catalog = empty_catalog()
    for name, kind, contexts in [('The Glass Comet', 'movie', ['self']),
                                  ('Station of Paper Moons', 'series', ['together']),
                                  ('The Clockwork Orchard', 'movie', ['family'])]:
        t = dict(id=str(uuid.uuid4()), title=name, type=kind, year=None, platform='Unconfirmed', contexts=contexts,
                 status='unknown', rating=None, comment='', sourceUrl='', archived=False)
        catalog['titles'].append(t)
        for context in contexts: catalog['lists'][context].append(t['id'])
    return catalog


def seed_demo(store):
    def action(c):
        require(not c['titles'])
        demo = demo_catalog()
        demo['revision'] = c['revision'] + 1
        demo['operationIds'] = c['operationIds'][:]
        c.clear()
        c.update(demo)
        return projection(c), True
    return store._transaction(action)


def read_import(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_BYTES)
        raw = f.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES)
    return parse_json(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Private catalog server and explicit synthetic-data tools.')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('password-hash', help='Prompt securely and print a scrypt configuration hash.')
    serve = commands.add_parser('serve', help='Start the authenticated same-origin server.')
    serve.add_argument('--data-dir', required=True, help='Dedicated private catalog directory, not an entire notes directory.')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8080)
    serve.add_argument('--insecure-loopback', action='store_true', help='Explicit HTTP-only development cookie exception; loopback bind only.')
    serve.add_argument('--origin', default=None, help='Trusted public HTTPS origin; alternatively QUE_VEURE_ORIGIN.')
    seed = commands.add_parser('seed-demo', help='Atomically seed invented examples into an empty catalog only.')
    seed.add_argument('--data-dir', required=True)
    imp = commands.add_parser('import-json', help='Replace titles/orders from validated full-schema JSON; preserve existing dedup markers and Markdown body.')
    imp.add_argument('--data-dir', required=True)
    imp.add_argument('file')
    exp = commands.add_parser('export-json', help='Export full-schema backup JSON (including dedup markers; no Markdown body).')
    exp.add_argument('--data-dir', required=True)
    exp.add_argument('--output', help='Create a new private file; otherwise write JSON to stdout.')
    args = parser.parse_args(argv)
    try:
        if args.command == 'password-hash':
            first = getpass.getpass('Password: ')
            if first != getpass.getpass('Confirm password: '):
                raise ValueError('Passwords do not match.')
            print(hash_password(first))
        elif args.command == 'serve':
            server = make_server(args.data_dir, password_hash=os.environ.get('QUE_VEURE_PASSWORD_HASH', ''),
                                 host=args.host, port=args.port, insecure_loopback=args.insecure_loopback,
                                 trusted_origin=args.origin or os.environ.get('QUE_VEURE_ORIGIN'))
            print('Catalog server ready.', flush=True)
            try: server.serve_forever()
            except KeyboardInterrupt: pass
            finally: server.server_close()
        elif args.command == 'seed-demo':
            seed_demo(Store(args.data_dir))
            print('Synthetic demo catalog created.')
        elif args.command == 'import-json':
            source = read_import(args.file)
            Store(args.data_dir).import_catalog(source)
            print('Catalog imported.')
        elif args.command == 'export-json':
            raw = (json.dumps(Store(args.data_dir).export_catalog(), ensure_ascii=True, indent=2) + '\n').encode()
            if args.output:
                fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'wb') as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
            else:
                sys.stdout.write(raw.decode())
        return 0
    except (StoreError, ValueError, OSError):
        # Do not expose filenames, document contents, supplied passwords, or tracebacks.
        print('Command failed: invalid configuration, catalog, or inaccessible storage.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
