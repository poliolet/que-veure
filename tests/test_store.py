
import json
from pathlib import Path
import tempfile
import unittest
import uuid
from unittest.mock import patch

from app.store import Store, StoreError, empty_catalog


def title(contexts=None):
    return dict(id=str(uuid.uuid4()), title='The Glass Comet', type='movie', year=None,
                platform='Unconfirmed', contexts=contexts or ['self'], status='unknown',
                rating=None, comment='', sourceUrl='', archived=False)


def operation(kind, payload, revision=0, oid=None):
    return dict(operationId=oid or str(uuid.uuid4()), baseRevision=revision, type=kind, payload=payload)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'data')

    def test_empty_and_projection(self):
        self.assertEqual(self.store.read(), {k:v for k,v in empty_catalog().items() if k != 'operationIds'})
        self.assertNotIn('operationIds', self.store.read())

    def test_add_update_context_order_archive_restore(self):
        t = title(['self', 'family'])
        result = self.store.apply(operation('add', {'title': t}))
        self.assertEqual(result['lists']['family'], [t['id']])
        result = self.store.apply(operation('update', {'id':t['id'], 'changes':{'contexts':['together'], 'status':'watched'}}, 1))
        self.assertEqual(result['lists'], dict(self=[], together=[t['id']], family=[]))
        self.assertIsNone(result['titles'][0]['rating'])
        self.assertTrue(self.store.apply(operation('archive', {'id':t['id']}, 2))['titles'][0]['archived'])
        self.assertFalse(self.store.apply(operation('restore', {'id':t['id']}, 3))['titles'][0]['archived'])

    def test_dedup_precedes_revision_and_conflict_is_atomic(self):
        op = operation('add', {'title':title()})
        self.store.apply(op)
        self.assertEqual(self.store.apply(op)['revision'], 1)
        before = self.store.path.read_bytes()
        with self.assertRaises(StoreError) as caught:
            self.store.apply(operation('add', {'title':title()}))
        self.assertEqual(caught.exception.code, 'revision_conflict')
        self.assertEqual(before, self.store.path.read_bytes())

    def test_bad_inputs_do_not_mutate(self):
        t = title()
        self.store.apply(operation('add', {'title':t}))
        before = self.store.path.read_bytes()
        bad = [operation('reorder', {'context':'self', 'ids':[]}, 1),
               operation('update', {'id':t['id'], 'changes':{'id':str(uuid.uuid4())}}, 1),
               operation('update', {'id':t['id'], 'changes':{'year':True}}, 1),
               operation('update', {'id':t['id'], 'changes':{'sourceUrl':'javascript:alert(1)'}}, 1),
               operation('update', {'id':t['id'], 'changes':{'contexts':['self','self']}}, 1)]
        for op in bad:
            with self.subTest(op=op), self.assertRaises(StoreError):
                self.store.apply(op)
            self.assertEqual(before, self.store.path.read_bytes())

    def test_body_preserved_and_atomic_failure(self):
        self.store.read()
        body = 'Free body\n\nUntouched Ω\r\n'
        self.store.path.write_bytes(self.store.path.read_bytes() + body.encode())
        self.store.apply(operation('add', {'title':title()}))
        self.assertTrue(self.store.path.read_bytes().endswith(body.encode()))
        before = self.store.path.read_bytes()
        with patch('app.store.os.replace', side_effect=OSError('synthetic failure')):
            with self.assertRaises(StoreError):
                self.store.apply(operation('add', {'title':title()}, 1))
        self.assertEqual(before, self.store.path.read_bytes())

    def test_corruption_and_symlink_fail_closed(self):
        self.store.read()
        self.store.path.write_text('---\n{"schemaVersion":99}\n---\n')
        before = self.store.path.read_bytes()
        with self.assertRaises(StoreError): self.store.read()
        self.assertEqual(before, self.store.path.read_bytes())
        self.store.path.unlink()
        target = Path(self.tmp.name) / 'target'
        target.write_text('do not touch')
        self.store.path.symlink_to(target)
        with self.assertRaises(StoreError): self.store.read()
        self.assertEqual(target.read_text(), 'do not touch')

    def test_import_validation_and_export(self):
        c = empty_catalog()
        c['titles'] = [title()]
        with self.assertRaises(StoreError): self.store.import_catalog(c)
        self.assertEqual(self.store.read()['revision'], 0)
        c['lists']['self'] = [c['titles'][0]['id']]
        self.store.import_catalog(c)
        self.assertEqual(self.store.export_catalog()['titles'], c['titles'])

    def test_exact_reorder_and_capacity(self):
        a, b = title(), title()
        self.store.apply(operation('add', {'title':a}))
        self.store.apply(operation('add', {'title':b}, 1))
        self.assertEqual(self.store.apply(operation('reorder', {'context':'self','ids':[b['id'],a['id']]}, 2))['lists']['self'], [b['id'],a['id']])
        with patch('app.store.MAX_OPERATIONS', 3):
            with self.assertRaises(StoreError): self.store.apply(operation('archive', {'id':a['id']}, 3))

class StoreSecurityTests(unittest.TestCase):
    setUp = StoreTests.setUp
    def test_external_change_during_write_is_not_overwritten(self):
        self.store.read()

        external = self.store.path.read_bytes() + b'External body\n'
        original_raw = self.store._raw
        calls = 0
        def changed(fd):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.store.path.write_bytes(external)
            return original_raw(fd)
        with patch.object(self.store, '_raw', changed):
            with self.assertRaises(StoreError) as caught:
                self.store.apply(operation('add', {'title':title()}))
        self.assertEqual(caught.exception.code, 'storage_conflict')
        self.assertEqual(self.store.path.read_bytes(), external)
        self.assertEqual(list(self.store.root.glob('.catalog-*')), [])

    def test_thread_race_has_one_winner_and_retry_dedups(self):
        import concurrent.futures
        self.store.read()
        barrier = __import__('threading').Barrier(8)
        ops = [operation('add', {'title':title()}) for _ in range(8)]
        def attempt(op):
            peer = Store(self.store.root)
            barrier.wait(timeout=5)
            try:
                return peer.apply(op)['revision']
            except StoreError as e:
                return e.code
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            results = list(pool.map(attempt, ops))
        self.assertEqual(results.count(1), 1)
        self.assertEqual(results.count('revision_conflict'), 7)
        self.assertEqual(len(self.store.read()['titles']), 1)

    def test_interprocess_serialization(self):
        import subprocess
        import sys
        self.store.read()
        code = '''import json,sys
from app.store import Store,StoreError
try:
 Store(sys.argv[1]).apply(json.loads(sys.argv[2]))
except StoreError as e:
 sys.exit(9 if e.code == 'revision_conflict' else 10)
'''
        procs = [subprocess.Popen([sys.executable, '-c', code, str(self.store.root), json.dumps(operation('add', {'title':title()}))], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={'PYTHONDONTWRITEBYTECODE':'1'}) for _ in range(6)]
        results = []
        for p in procs:
            out, err = p.communicate(timeout=10)
            self.assertEqual(out, b'')
            self.assertEqual(err, b'')
            results.append(p.returncode)
        self.assertEqual(results.count(0), 1)
        self.assertEqual(results.count(9), 5)
        self.assertEqual(self.store.read()['revision'], 1)

    def test_symlink_root_lock_and_hardlink_rejected(self):
        import os
        target = Path(self.tmp.name)/'real'
        target.mkdir()
        link = Path(self.tmp.name)/'link'
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaises(StoreError): Store(link)
        self.store.read()
        lock = self.store.root/'.catalog.lock'
        lock.unlink()
        lock.symlink_to(self.store.path)
        with self.assertRaises(StoreError): self.store.read()
        lock.unlink()
        os.link(self.store.path, self.store.root/'alias')
        with self.assertRaises(StoreError): self.store.read()

    def test_malformed_schema_bounds_and_import_atomicity(self):
        self.store.read()
        before = self.store.path.read_bytes()
        mutations = [lambda c:c.update(schemaVersion=True), lambda c:c.update(revision=True),
                     lambda c:c.update(extra='hidden'), lambda c:c.update(operationIds=['not-uuid']),
                     lambda c:c.update(titles=[dict(title(), year=True)]),
                     lambda c:c.update(titles=[dict(title(), title='x'*301)]),
                     lambda c:c.update(titles=[dict(title(), title='\\ud800')])]
        for mutate in mutations:
            c = empty_catalog()
            mutate(c)
            with self.assertRaises(StoreError): self.store.import_catalog(c)
            self.assertEqual(before, self.store.path.read_bytes())
        for raw in (b'---\n{"schemaVersion":1,"schemaVersion":1}\n---\n', b'---\n{bad}\n---\n', b'X'* (5*1024*1024+1)):
            self.store.path.write_bytes(raw)
            with self.assertRaises(StoreError): self.store.read()
            self.assertEqual(raw, self.store.path.read_bytes())

    def test_import_never_forgets_dedup_markers(self):
        op = operation('add', {'title':title()})
        self.store.apply(op)
        self.store.import_catalog(empty_catalog())
        self.assertEqual(self.store.apply(op)['titles'], [])
        self.assertEqual(self.store.read()['revision'], 2)

    def test_external_same_revision_edit_between_requests_is_detected(self):
        t = title()
        self.store.apply(operation('add', {'title':t}))
        data = self.store.export_catalog()
        data['titles'][0]['title'] = 'Externally Altered Synthetic Title'
        self.store.path.write_text('---\n' + json.dumps(data) + '\n---\n')
        before = self.store.path.read_bytes()
        with self.assertRaises(StoreError) as caught:
            self.store.apply(operation('archive', {'id':t['id']}, 1))
        self.assertEqual(caught.exception.code, 'storage_conflict')
        self.assertEqual(before, self.store.path.read_bytes())

    def test_missing_previously_existing_catalog_is_not_recreated(self):
        self.store.read()
        self.store.path.unlink()
        with self.assertRaises(StoreError): self.store.read()
        self.assertFalse(self.store.path.exists())

    def test_insecure_existing_catalog_permissions_fail_closed(self):
        self.store.read()
        original = self.store.path.read_bytes()
        self.store.path.chmod(0o644)
        with self.assertRaises(StoreError): self.store.read()
        self.assertEqual(self.store.path.read_bytes(), original)

    def test_private_modes(self):
        self.store.read()
        self.assertEqual(self.store.root.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.store.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.store.root/'.catalog.lock').stat().st_mode & 0o777, 0o600)

if __name__ == '__main__': unittest.main()
