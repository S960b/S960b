"""Filesystem tests on temporary directories, using no installed service."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import local_release as r


class Release(unittest.TestCase):
    def test_repack(self):
        raw = io.BytesIO()
        raw.write(b'#!/usr/bin/env python3\n')
        with zipfile.ZipFile(raw,'w') as archive:
            archive.writestr('__main__.py',b'VPIN = "before"')
            archive.writestr('data', b'unchanged')
        new = r.repack(raw.getvalue(),'__main__.py',b'before',b'after')
        self.assertTrue(new.startswith(b'#!'))
        with zipfile.ZipFile(io.BytesIO(new)) as archive:
            self.assertEqual(archive.read('data'), b'unchanged')
            self.assertEqual(archive.read('__main__.py'), b'VPIN = "after"')
        with self.assertRaises(RuntimeError):
            r.repack(raw.getvalue(),'__main__.py',b'missing',b'after')

    def test_rollback_on_validation_failure(self):
        with tempfile.TemporaryDirectory() as root, patch.object(r,'HOME',Path(root)):
            before = {'one':b'old', 'two':b'other'}
            for rel,data in before.items():
                (r.HOME/rel).write_bytes(data)
                (r.HOME/rel).chmod(0o600)
            def stop():
                raise RuntimeError('failed validation')
            with self.assertRaisesRegex(RuntimeError,'failed validation'):
                r.switch(before,{'one':b'new','two':b'updated'},stop)
            for rel,data in before.items():
                self.assertEqual((r.HOME/rel).read_bytes(),data)

    def test_no_overwrite_on_drift(self):
        with tempfile.TemporaryDirectory() as root, patch.object(r,'HOME',Path(root)):
            (r.HOME/'one').write_bytes(b'changed')
            (r.HOME/'one').chmod(0o600)
            with self.assertRaisesRegex(RuntimeError,'concurrent update'):
                r.switch({'one':b'old'},{'one':b'new'},lambda:None)
            self.assertEqual((r.HOME/'one').read_bytes(),b'changed')

if __name__ == '__main__':
    unittest.main()
