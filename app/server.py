"""Same-origin HTTP API; no runtime dependencies or data-directory static access."""
import hmac
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import stat
from urllib.parse import urlsplit

from .auth import Auth
from .store import Store, StoreError, parse_json, keys, text

MAX_REQUEST = 128 * 1024
WEB_ROOT = Path(__file__).resolve().parent.parent / 'web'
STATIC = {'/':'index.html', '/index.html':'index.html', '/styles.css':'styles.css', '/app.js':'app.js',
          '/storage.js':'storage.js', '/sw.js':'sw.js', '/manifest.webmanifest':'manifest.webmanifest', '/icon.svg':'icon.svg'}
MIME = {'.html':'text/html; charset=utf-8', '.css':'text/css; charset=utf-8',
        '.js':'text/javascript; charset=utf-8', '.webmanifest':'application/manifest+json', '.svg':'image/svg+xml'}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = True

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(10)
        return sock, address


class Handler(BaseHTTPRequestHandler):
    server_version = 'QueVeure'
    sys_version = ''

    def log_message(self, *_):
        pass

    def _send(self, status, value, cookie=None, content_type='application/json; charset=utf-8'):
        raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=True, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store' if self.path.startswith('/api') else 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        if cookie: self.send_header('Set-Cookie', cookie)
        self.end_headers()
        if self.command != 'HEAD': self.wfile.write(raw)

    def _error(self, status, code, message, catalog=None):
        value = {'error':{'code':code, 'message':message}}
        if catalog is not None: value['catalog'] = catalog
        self._send(status, value)

    def send_error(self, code, message=None, explain=None):
        self._error(code, 'http_error', 'Invalid HTTP request.')

    def _session(self):
        token = ''
        try:
            cookie = SimpleCookie()
            cookie.load(self.headers.get('Cookie', ''))
            if 'qv_session' in cookie: token = cookie['qv_session'].value
        except CookieError:
            pass
        return token, self.server.auth.session(token)

    def _origin(self):
        # Host is checked too: no DNS-rebinding or trusting forwarded headers.
        expected = urlsplit(self.server.origin)
        host_values = self.headers.get_all('Host', [])
        if len(host_values) != 1 or host_values[0].lower() != expected.netloc.lower():
            raise StoreError('origin_denied', 'Request origin is not allowed.', 403)
        origins = self.headers.get_all('Origin', [])
        if len(origins) > 1 or (origins and origins[0] != self.server.origin):
            raise StoreError('origin_denied', 'Request origin is not allowed.', 403)

    def _body(self):
        if self.headers.get('Transfer-Encoding') is not None:
            raise StoreError('invalid_request', 'Transfer encoding is not supported.', 400)
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            raise StoreError('invalid_request', 'A content length is required.', 400)
        if len(lengths[0]) > 10 or int(lengths[0]) > MAX_REQUEST:
            raise StoreError('request_too_large', 'Request body is too large.', 413)
        length = int(lengths[0])
        content_types = self.headers.get_all('Content-Type', [])
        if len(content_types) != 1 or content_types[0].split(';')[0].strip().lower() != 'application/json':
            raise StoreError('json_required', 'JSON content type is required.', 415)
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise StoreError()
        return parse_json(raw)

    def _get(self):
        self._origin()
        if self.path == '/api/session':
            _, session = self._session()
            self._send(200, {'authenticated':True, 'csrfToken':session['csrfToken']} if session else {'authenticated':False})
        elif self.path == '/api/catalog':
            _, session = self._session()
            if not session:
                raise StoreError('authentication_required', 'Authentication is required.', 401)
            self._send(200, self.server.store.read())
        elif self.path in STATIC:
            # Never follow a source symlink, including a symlinked web root.
            rootfd = os.open(WEB_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fd = os.open(STATIC[self.path], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=rootfd)
                with os.fdopen(fd, 'rb') as f:
                    info = os.fstat(f.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_size > 2*1024*1024:
                        raise StoreError('not_found', 'Not found.', 404)
                    raw = f.read(2*1024*1024+1)
                    if len(raw) > 2*1024*1024: raise StoreError('not_found', 'Not found.', 404)
            finally:
                os.close(rootfd)
            self._send(200, raw, content_type=MIME[Path(STATIC[self.path]).suffix])
        else:
            raise StoreError('not_found', 'Not found.', 404)

    def _post(self):
        self._origin()
        if self.path not in ('/api/login', '/api/logout', '/api/operations'):
            raise StoreError('not_found', 'Not found.', 404)
        body = self._body()
        if self.path == '/api/login':
            keys(body, ('password',))
            text(body['password'], 1024, 1)
            token, status = self.server.auth.login(body['password'], self.client_address[0])
            if status != 200:
                raise StoreError('rate_limited' if status == 429 else 'invalid_credentials', 'Login unavailable. Try again later.' if status == 429 else 'Invalid credentials.', status)
            session = self.server.auth.session(token)
            self._send(200, {'authenticated':True, 'csrfToken':session['csrfToken']}, cookie=self.server.auth.cookie(token))
            return
        token, session = self._session()
        if not session:
            raise StoreError('authentication_required', 'Authentication is required.', 401)
        csrf_values = self.headers.get_all('X-CSRF-Token', [])
        if len(csrf_values) != 1 or not csrf_values[0].isascii() or not hmac.compare_digest(csrf_values[0], session['csrfToken']):
            raise StoreError('csrf_denied', 'CSRF token is required.', 403)
        if self.path == '/api/logout':
            keys(body, ())
            self.server.auth.logout(token)
            self._send(200, {'authenticated':False}, cookie=self.server.auth.cookie(clear=True))
        else:
            self._send(200, self.server.store.apply(body))

    def _run(self, action):
        try:
            action()
        except StoreError as e:
            self._error(e.status, e.code, e.message, e.catalog)
        except FileNotFoundError:
            self._error(404, 'not_found', 'Not found.')
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception:
            self._error(500, 'internal_error', 'Request could not be completed.')

    def do_GET(self): self._run(self._get)
    def do_POST(self): self._run(self._post)
    def do_HEAD(self): self._run(self._get)
    def do_OPTIONS(self): self._error(405, 'method_not_allowed', 'Method not allowed.')
    do_PUT = do_DELETE = do_PATCH = do_OPTIONS


def make_server(data_dir, *, password_hash, host='127.0.0.1', port=8080, insecure_loopback=False, trusted_origin=None):
    if insecure_loopback and host not in ('127.0.0.1', 'localhost'):
        raise ValueError('Insecure development cookies require a loopback-only bind.')
    auth = Auth(password_hash, secure=not insecure_loopback)
    if trusted_origin is not None:
        try:
            parsed = urlsplit(trusted_origin)
            if (parsed.scheme not in ('http','https') or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password
                or any(c.isspace() for c in trusted_origin)):
                raise ValueError()
            _ = parsed.port
            if parsed.scheme != 'https' and not insecure_loopback:
                raise ValueError()
            if insecure_loopback and parsed.hostname not in ('127.0.0.1','localhost'):
                raise ValueError()
        except ValueError:
            raise ValueError('Trusted origin must be an HTTPS origin (loopback HTTP only in explicit development mode).') from None
    store = Store(data_dir)
    store.read()  # Fail startup on malformed or inaccessible data, never overwrite it.
    server = Server((host, port), Handler)
    server.store, server.auth = store, auth
    server.origin = trusted_origin or ('http://' + host + ':' + str(server.server_port))
    return server
