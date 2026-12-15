import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

from app.auth import Auth, hash_password
from app.__main__ import main
from app.store import Store


class AuthTests(unittest.TestCase):
    def test_hash_verification_and_random_salts(self):
        password = 'synthetic-' + uuid.uuid4().hex
        encoded = hash_password(password)
        self.assertNotEqual(encoded, hash_password(password))
        auth = Auth(encoded)
        token, status = auth.login(password, 'loopback')
        self.assertEqual(status, 200)
        self.assertTrue(auth.session(token))
        self.assertEqual(auth.login('synthetic-wrong', 'loopback')[1], 401)
        self.assertIn('; Secure', auth.cookie(token))
        auth.logout(token)
        self.assertIsNone(auth.session(token))

    def test_malformed_hash_rejected(self):
        for encoded in ('', 'plaintext', 'scrypt$999999999$8$1$00$00', None):
            with self.assertRaises(ValueError): Auth(encoded)

    def test_session_and_throttle_capacity_bounded(self):
        auth = Auth(hash_password('synthetic-' + uuid.uuid4().hex))
        auth.attempts = {str(i):(1, float('inf')) for i in range(1024)}
        self.assertEqual(auth.login('synthetic-wrong', 'new')[1], 429)


class CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, '-m', 'app', *map(str,args)], capture_output=True, timeout=10,
                              env={'PYTHONDONTWRITEBYTECODE':'1'})

    def test_seed_export_import_and_no_implicit_demo(self):
        source, target = self.root/'source', self.root/'target'
        self.assertEqual(Store(source).read()['titles'], [])
        result = self.run_cli('seed-demo', '--data-dir', source)
        self.assertEqual(result.returncode, 0, result.stderr)
        backup = self.root/'backup.json'
        self.assertEqual(self.run_cli('export-json', '--data-dir', source, '--output', backup).returncode, 0)
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.run_cli('import-json', '--data-dir', target, backup).returncode, 0)
        self.assertEqual(Store(source).read()['titles'], Store(target).read()['titles'])
        self.assertEqual(len(Store(target).read()['titles']), 3)
        before = (source/'catalog.md').read_bytes()
        self.assertEqual(self.run_cli('seed-demo', '--data-dir', source).returncode, 1)
        self.assertEqual(before, (source/'catalog.md').read_bytes())
        self.assertEqual(self.run_cli('export-json', '--data-dir', source, '--output', backup).returncode, 1)
        backup.write_text('{"wrong":"schema"}')
        self.assertEqual(self.run_cli('import-json', '--data-dir', source, backup).returncode, 1)
        self.assertEqual(before, (source/'catalog.md').read_bytes())

    def test_password_prompt_not_argument_and_startup_requires_hash(self):
        secret = 'synthetic-' + uuid.uuid4().hex
        output = io.StringIO()
        with patch('app.__main__.getpass.getpass', side_effect=[secret, secret]), contextlib.redirect_stdout(output):
            self.assertEqual(main(['password-hash']), 0)
        self.assertNotIn(secret, output.getvalue())
        self.assertTrue(output.getvalue().startswith('scrypt$'))
        result = self.run_cli('serve', '--data-dir', self.root/'empty', '--port', '0')
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(str(self.root).encode(), result.stderr)
        self.assertNotIn(b'Traceback', result.stderr)
        self.assertFalse((self.root/'empty').exists())

    def test_cli_serve_real_http(self):
        import http.client
        import socket

        password = 'synthetic-' + uuid.uuid4().hex
        # Ask the OS for an unused loopback port, then start the actual CLI.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = {'QUE_VEURE_PASSWORD_HASH':hash_password(password), 'PYTHONDONTWRITEBYTECODE':'1'}
        proc = subprocess.Popen([sys.executable, '-m', 'app', 'serve', '--data-dir', str(self.root/'runtime'), '--port', str(port), '--insecure-loopback'], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertEqual(proc.stdout.readline(), b'Catalog server ready.\n')
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
            conn.request('POST', '/api/login', body=json.dumps({'password':password}), headers={'Content-Type':'application/json'})
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertTrue(json.loads(response.read())['authenticated'])
            self.assertNotIn('Secure', response.getheader('Set-Cookie'))
            conn.close()
        finally:
            proc.terminate()
            out, err = proc.communicate(timeout=10)
        self.assertEqual(err, b'')
        self.assertNotIn(password.encode(), out)

if __name__ == '__main__': unittest.main()
