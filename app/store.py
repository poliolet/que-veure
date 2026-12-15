"""Bounded single-file catalog with serialized, atomic transactions."""
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import threading
import uuid
from urllib.parse import urlsplit

MAX_BYTES = 5 * 1024 * 1024
MAX_TITLES = 2000
MAX_OPERATIONS = 20000
CONTEXTS = ('self', 'together', 'family')
TITLE_FIELDS = {'id', 'title', 'type', 'year', 'platform', 'contexts', 'status', 'rating', 'comment', 'sourceUrl', 'archived'}
_LOCKS = {}
_LOCKS_GUARD = threading.Lock()


class StoreError(Exception):
    def __init__(self, code='invalid_data', message='Invalid catalog or operation.', status=400, catalog=None):
        super().__init__(message)
        self.code, self.message, self.status, self.catalog = code, message, status, catalog


def require(condition):
    if not condition:
        raise StoreError()


def keys(value, expected):
    require(type(value) is dict and set(value) == set(expected))


def valid_uuid(value):
    require(type(value) is str and len(value) == 36)
    try:
        require(str(uuid.UUID(value)) == value)
    except (ValueError, AttributeError):
        raise StoreError() from None


def text(value, maximum, minimum=0):
    require(type(value) is str and minimum <= len(value) <= maximum and '\x00' not in value)
    try:
        value.encode('utf-8')
    except UnicodeError:
        raise StoreError() from None


def validate_title(t):
    keys(t, TITLE_FIELDS)
    valid_uuid(t['id'])
    text(t['title'], 300, 1)
    require(bool(t['title'].strip()))
    require(t['type'] in ('movie', 'series'))
    require(t['year'] is None or (type(t['year']) is int and 1888 <= t['year'] <= 2200))
    text(t['platform'], 200)
    require(type(t['contexts']) is list and 1 <= len(t['contexts']) <= 3)
    require(all(type(x) is str and x in CONTEXTS for x in t['contexts']))
    require(len(set(t['contexts'])) == len(t['contexts']))
    require(t['status'] in ('unknown', 'planned', 'watching', 'watched', 'dropped'))
    require(t['rating'] is None or t['rating'] in ('loved', 'liked', 'neutral', 'disliked'))
    text(t['comment'], 5000)
    text(t['sourceUrl'], 2048)
    if t['sourceUrl']:
        try:
            u = urlsplit(t['sourceUrl'])
            require(u.scheme in ('http', 'https') and bool(u.hostname) and not u.username and not u.password)
            require(not any(c.isspace() or ord(c) < 32 for c in t['sourceUrl']))
            _ = u.port
        except ValueError:
            raise StoreError() from None
    require(type(t['archived']) is bool)


def empty_catalog():
    return dict(schemaVersion=1, revision=0, titles=[], lists={c:[] for c in CONTEXTS}, operationIds=[])


def validate_catalog(c):
    keys(c, empty_catalog())
    require(type(c['schemaVersion']) is int and c['schemaVersion'] == 1)
    require(type(c['revision']) is int and 0 <= c['revision'] <= 9007199254740991)
    require(type(c['titles']) is list and len(c['titles']) <= MAX_TITLES)
    ids = set()
    for t in c['titles']:
        validate_title(t)
        require(t['id'] not in ids)
        ids.add(t['id'])
    keys(c['lists'], CONTEXTS)
    for context in CONTEXTS:
        order = c['lists'][context]
        require(type(order) is list and len(order) <= MAX_TITLES)
        for item in order: valid_uuid(item)
        require(len(set(order)) == len(order))
        require(set(order) == {t['id'] for t in c['titles'] if context in t['contexts']})
    ledger = c['operationIds']
    require(type(ledger) is list and len(ledger) <= MAX_OPERATIONS)
    for oid in ledger: valid_uuid(oid)
    require(len(set(ledger)) == len(ledger))
    return c


def projection(c):
    return copy.deepcopy({k:v for k,v in c.items() if k != 'operationIds'})


def parse_json(raw):
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result)
            result[k] = v
        return result
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=lambda _: require(False))
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise StoreError() from None


def safe_root(path):
    path = Path(os.path.abspath(path))
    # Reject symlinks in every existing component, including the root itself.
    current = Path(path.anchor)
    for component in path.parts[1:]:
        current = current / component
        try:
            require(not stat.S_ISLNK(current.lstat().st_mode))
        except FileNotFoundError:
            pass
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(stat.S_ISDIR(path.lstat().st_mode))
    os.chmod(path, 0o700)
    return path


class Store:
    def __init__(self, root):
        self.root = safe_root(root)
        self.path = self.root / 'catalog.md'
        self._root_identity = (self.root.stat().st_dev, self.root.stat().st_ino)
        self._last_fingerprint = None
        self._last_revision = None
        with _LOCKS_GUARD:
            self._thread_lock = _LOCKS.setdefault(str(self.root), threading.RLock())

    def _root_fd(self):
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        s = os.fstat(fd)
        if (s.st_dev, s.st_ino) != self._root_identity:
            os.close(fd)
            raise StoreError('storage_error', 'Storage is unavailable.', 500)
        return fd

    def _raw(self, fd):
        try:
            filefd = os.open('catalog.md', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        except FileNotFoundError:
            return None
        try:
            s = os.fstat(filefd)
            require(stat.S_ISREG(s.st_mode) and s.st_size <= MAX_BYTES and s.st_nlink == 1 and not (s.st_mode & 0o077))
            with os.fdopen(filefd, 'rb', closefd=False) as f:
                raw = f.read(MAX_BYTES + 1)
            require(len(raw) <= MAX_BYTES)
            return raw
        finally:
            os.close(filefd)

    def _load(self, fd):
        raw = self._raw(fd)
        if raw is None:
            if self._last_fingerprint is not None:
                raise StoreError('storage_conflict', 'Catalog changed outside this transaction.', 409)
            return empty_catalog(), b'', None
        require(raw.startswith(b'---\n'))
        split = raw.find(b'\n---\n', 4)
        require(split != -1)
        catalog = validate_catalog(parse_json(raw[4:split]))
        fingerprint = self._fingerprint(catalog)
        if self._last_fingerprint is not None and (catalog['revision'] < self._last_revision or
                (catalog['revision'] == self._last_revision and fingerprint != self._last_fingerprint)):
            raise StoreError('storage_conflict', 'Catalog changed outside this transaction.', 409)
        return catalog, raw[split + 5:], raw

    @staticmethod
    def _fingerprint(catalog):
        return hashlib.sha256(json.dumps(catalog, sort_keys=True, ensure_ascii=True).encode()).digest()

    def _write(self, fd, catalog, body, original):
        validate_catalog(catalog)
        raw = b'---\n' + json.dumps(catalog, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8') + b'\n---\n' + body
        require(len(raw) <= MAX_BYTES)
        name = '.catalog-' + uuid.uuid4().hex
        tempfd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(tempfd, 'wb') as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            # Cooperating writers serialize; also detect external edits during a transaction.
            if self._raw(fd) != original:
                raise StoreError('storage_conflict', 'Catalog changed outside this transaction.', 409)
            os.replace(name, 'catalog.md', src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            try: os.unlink(name, dir_fd=fd)
            except FileNotFoundError: pass

    def _transaction(self, action):
        with self._thread_lock:
            fd = lockfd = None
            try:
                fd = self._root_fd()
                lockfd = os.open('.catalog.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=fd)
                require(stat.S_ISREG(os.fstat(lockfd).st_mode) and os.fstat(lockfd).st_nlink == 1)
                os.fchmod(lockfd, 0o600)
                fcntl.flock(lockfd, fcntl.LOCK_EX)
                c, body, raw = self._load(fd)
                result, changed = action(c)
                if changed or raw is None:
                    self._write(fd, c, body, raw)
                self._last_fingerprint = self._fingerprint(c)
                self._last_revision = c['revision']
                return result
            except OSError:
                raise StoreError('storage_error', 'Storage is unavailable.', 500) from None
            finally:
                if lockfd is not None: os.close(lockfd)
                if fd is not None: os.close(fd)

    def read(self):
        return self._transaction(lambda c: (projection(c), False))

    def export_catalog(self):
        return self._transaction(lambda c: (copy.deepcopy(c), False))

    def import_catalog(self, source):
        source = copy.deepcopy(validate_catalog(source))
        def action(c):
            ledger = list(dict.fromkeys(c['operationIds'] + source['operationIds']))
            require(len(ledger) <= MAX_OPERATIONS)
            source['operationIds'] = ledger
            source['revision'] = max(c['revision'], source['revision']) + 1
            c.clear()
            c.update(source)
            return projection(c), True
        return self._transaction(action)

    def apply(self, op):
        keys(op, ('operationId', 'baseRevision', 'type', 'payload'))
        valid_uuid(op['operationId'])
        require(type(op['baseRevision']) is int and 0 <= op['baseRevision'] <= 9007199254740991)
        require(type(op['type']) is str and op['type'] in ('add', 'update', 'reorder', 'archive', 'restore'))
        require(type(op['payload']) is dict)
        def action(c):
            if op['operationId'] in c['operationIds']:
                return projection(c), False
            if op['baseRevision'] != c['revision']:
                raise StoreError('revision_conflict', 'Catalog revision has changed.', 409, projection(c))
            require(len(c['operationIds']) < MAX_OPERATIONS)
            p, kind = op['payload'], op['type']
            by_id = {t['id']:t for t in c['titles']}
            if kind == 'add':
                keys(p, ('title',))
                t = copy.deepcopy(p['title'])
                validate_title(t)
                require(not t['archived'] and t['id'] not in by_id and len(c['titles']) < MAX_TITLES)
                c['titles'].append(t)
            elif kind == 'update':
                keys(p, ('id', 'changes'))
                valid_uuid(p['id'])
                require(p['id'] in by_id)
                require(type(p['changes']) is dict and bool(p['changes']) and set(p['changes']) <= TITLE_FIELDS - {'id', 'archived'})
                t = by_id[p['id']]
                t.update(copy.deepcopy(p['changes']))
                validate_title(t)
            elif kind == 'reorder':
                keys(p, ('context', 'ids'))
                require(type(p['context']) is str and p['context'] in CONTEXTS)
                require(type(p['ids']) is list)
                for item in p['ids']: valid_uuid(item)
                require(len(set(p['ids'])) == len(p['ids']) and set(p['ids']) == set(c['lists'][p['context']]))
                c['lists'][p['context']] = p['ids'][:]
            else:
                keys(p, ('id',))
                valid_uuid(p['id'])
                require(p['id'] in by_id)
                by_id[p['id']]['archived'] = kind == 'archive'
            # Keep surviving order; append new context members in title insertion order.
            for context in CONTEXTS:
                members = [t['id'] for t in c['titles'] if context in t['contexts']]
                c['lists'][context] = [i for i in c['lists'][context] if i in members]
                c['lists'][context] += [i for i in members if i not in c['lists'][context]]
            c['revision'] += 1
            c['operationIds'].append(op['operationId'])
            validate_catalog(c)
            return projection(c), True
        return self._transaction(action)
