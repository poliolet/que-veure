import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import patch

from app.auth import hash_password
from app.server import MAX_REQUEST, make_server
from app.store import MAX_TITLES, empty_catalog
from test_store import title, operation


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = 'synthetic-' + uuid.uuid4().hex
        cls.password_hash = hash_password(cls.password)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = make_server(Path(self.tmp.name) / 'data', password_hash=self.password_hash,
                                  port=0, insecure_loopback=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.origin = 'http://127.0.0.1:' + str(self.server.server_port)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, body=None, cookie=None, csrf=None, origin=None, content_type='application/json'):
        headers = {}
        if cookie: headers['Cookie'] = cookie
        if csrf: headers['X-CSRF-Token'] = csrf
        if origin: headers['Origin'] = origin
        if body is not None:
            headers['Content-Type'] = content_type
            if not isinstance(body, bytes): body = json.dumps(body).encode()
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        raw = response.read()
        result = (response.status, dict(response.getheaders()), raw)
        conn.close()
        return result

    def login(self):
        status, headers, raw = self.request('POST', '/api/login', {'password':self.password}, origin=self.origin)
        self.assertEqual(status, 200)
        return headers['Set-Cookie'].split(';')[0], json.loads(raw)['csrfToken']

    def test_auth_csrf_origin_json_and_operation(self):
        self.assertEqual(json.loads(self.request('GET', '/api/session')[2]), {'authenticated':False})
        self.assertEqual(self.request('GET', '/api/catalog')[0], 401)
        cookie, csrf = self.login()
        self.assertEqual(self.request('GET', '/api/catalog', cookie=cookie)[0], 200)
        op = operation('add', {'title':title()})
        self.assertEqual(self.request('POST', '/api/operations', op, cookie=cookie)[0], 403)
        self.assertEqual(self.request('POST', '/api/operations', op, cookie=cookie, csrf=csrf, origin='https://invalid.example')[0], 403)
        self.assertEqual(self.request('POST', '/api/operations', op, cookie=cookie, csrf=csrf, content_type='text/plain')[0], 415)
        status, headers, raw = self.request('POST', '/api/operations', op, cookie=cookie, csrf=csrf, origin=self.origin)
        self.assertEqual(status, 200)
        catalog = json.loads(raw)
        self.assertEqual(set(catalog), {'schemaVersion','revision','titles','lists'})
        self.assertEqual(catalog['revision'], 1)
        status, _, raw = self.request('POST', '/api/operations', operation('add', {'title':title()}), cookie=cookie, csrf=csrf)
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(raw)['catalog'], catalog)
        self.assertEqual(self.request('POST', '/api/logout', {}, cookie=cookie, csrf=csrf)[0], 200)
        self.assertEqual(self.request('GET', '/api/catalog', cookie=cookie)[0], 401)

    def test_cookie_expiry_and_security_headers(self):
        _, headers, raw = self.request('POST', '/api/login', {'password':self.password})
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        self.assertIn('no-store', headers['Cache-Control'])
        self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
        cookie = headers['Set-Cookie'].split(';')[0]
        with patch('app.auth.time.time', return_value=time.time()+8*3600+1):
            self.assertEqual(self.request('GET', '/api/catalog', cookie=cookie)[0], 401)

    def test_login_throttle_and_bounds(self):
        for _ in range(5):
            self.assertEqual(self.request('POST', '/api/login', {'password':'synthetic-wrong'})[0], 401)
        self.assertEqual(self.request('POST', '/api/login', {'password':self.password})[0], 429)
        self.assertEqual(self.request('POST', '/api/login', b'x'*(MAX_REQUEST+1))[0], 413)

    def test_maximum_catalog_reorder_over_http_and_oversize_rejection(self):
        catalog = empty_catalog()
        catalog['titles'] = [title() for _ in range(MAX_TITLES)]
        catalog['lists']['self'] = [t['id'] for t in catalog['titles']]
        self.server.store.import_catalog(catalog)
        cookie, csrf = self.login()
        current = json.loads(self.request('GET', '/api/catalog', cookie=cookie)[2])
        ids = list(reversed(current['lists']['self']))
        op = operation('reorder', {'context':'self', 'ids':ids}, current['revision'])
        raw = json.dumps(op, separators=(',', ':')).encode()
        self.assertGreater(len(raw), 65536)
        self.assertLessEqual(len(raw), 128*1024)
        status, _, response = self.request('POST', '/api/operations', raw, cookie=cookie, csrf=csrf)
        self.assertEqual(status, 200)
        result = json.loads(response)
        self.assertEqual(result['lists']['self'], ids)
        self.assertEqual(result['revision'], current['revision']+1)
        self.assertEqual(json.loads(self.request('GET', '/api/catalog', cookie=cookie)[2]), result)
        before = self.server.store.path.read_bytes()
        status, _, response = self.request('POST', '/api/operations', b' '*(128*1024+1), cookie=cookie, csrf=csrf)
        self.assertEqual(status, 413)
        self.assertEqual(json.loads(response)['error']['code'], 'request_too_large')
        self.assertEqual(self.server.store.path.read_bytes(), before)

    def test_malformed_no_leaks_and_static_isolation(self):
        cookie, csrf = self.login()
        for raw in (b'{', b'{"password":"a","password":"b"}', b'[]'):
            status, _, data = self.request('POST', '/api/operations', raw, cookie=cookie, csrf=csrf)
            self.assertEqual(status, 400)
            self.assertNotIn(str(self.tmp.name).encode(), data)
        for path in ('/catalog.md','/app/store.py','/../app/store.py','/%2e%2e/app/store.py','/.catalog.lock','/README.md','/api/catalog?file=catalog.md'):
            status, _, raw = self.request('GET', path)
            self.assertIn(status, (401,404))
            self.assertNotIn(b'import fcntl', raw)
        self.assertEqual(self.request('GET', '/api/catalog', cookie=cookie)[0], 200)
        self.server.store.path.write_text('broken synthetic document')
        status, _, raw = self.request('GET', '/api/catalog', cookie=cookie)
        self.assertEqual(status, 400)
        self.assertNotIn(b'broken synthetic', raw)

    def test_static_allowlist_mime_and_symlink_safety(self):
        root = Path(self.tmp.name)/'synthetic-web'
        root.mkdir()
        (root/'index.html').write_text('<!doctype html><title>Synthetic</title>')
        (root/'app.js').write_text('export const synthetic = true;')
        (root/'private.txt').write_text('synthetic nonpublic fixture')
        with patch('app.server.WEB_ROOT', root):
            status, headers, raw = self.request('GET', '/')
            self.assertEqual(status, 200)
            self.assertEqual(headers['Content-Type'], 'text/html; charset=utf-8')
            self.assertIn(b'Synthetic', raw)
            self.assertEqual(self.request('GET', '/app.js')[0], 200)
            self.assertEqual(self.request('GET', '/private.txt')[0], 404)
            (root/'app.js').unlink()
            (root/'app.js').symlink_to(root/'private.txt')
            status, _, raw = self.request('GET', '/app.js')
            self.assertNotEqual(status, 200)
            self.assertNotIn(b'synthetic nonpublic fixture', raw)
        link = Path(self.tmp.name)/'symlink-web'
        link.symlink_to(root, target_is_directory=True)
        with patch('app.server.WEB_ROOT', link):
            self.assertNotEqual(self.request('GET', '/')[0], 200)

    def test_invalid_operation_preserves_file_and_body_is_never_public(self):
        cookie, csrf = self.login()
        self.server.store.path.write_bytes(self.server.store.path.read_bytes() + b'SYNTHETIC PRIVATE BODY')
        before = self.server.store.path.read_bytes()
        t = title()
        t['archived'] = True
        status, _, raw = self.request('POST', '/api/operations', operation('add', {'title':t}), cookie=cookie, csrf=csrf)
        self.assertEqual(status, 400)
        self.assertEqual(before, self.server.store.path.read_bytes())
        status, _, raw = self.request('GET', '/api/catalog', cookie=cookie)
        self.assertEqual(status, 200)
        for forbidden in (b'SYNTHETIC PRIVATE BODY', b'operationIds', str(self.tmp.name).encode()):
            self.assertNotIn(forbidden, raw)
        self.assertEqual(self.request('POST', '/api/operations', operation('add', {'title':title()}), cookie=cookie, csrf='\u00ff')[0], 403)

    def test_secure_default_and_missing_password(self):
        with self.assertRaises(ValueError):
            make_server(Path(self.tmp.name)/'other', password_hash='', port=0)
        with self.assertRaises(ValueError):
            make_server(Path(self.tmp.name)/'other', password_hash=self.password_hash, host='0.0.0.0', port=0, insecure_loopback=True)
        secure = make_server(Path(self.tmp.name)/'secure', password_hash=self.password_hash, port=0)
        try: self.assertTrue(secure.auth.secure)
        finally: secure.server_close()

if __name__ == '__main__': unittest.main()
