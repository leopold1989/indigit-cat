import errno
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.mcp_lab import native_process
from tools.mcp_lab.errors import LabError


class StoredBytesTests(unittest.TestCase):
    def _tempdir(self):
        temporary = tempfile.TemporaryDirectory(prefix='stored-bytes-')
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def test_scan_counts_files_including_partial(self):
        root = self._tempdir()
        (root / 'final.json').write_bytes(b'x' * 100)
        (root / 'unfinished.partial').write_bytes(b'y' * 200)
        self.assertEqual(native_process.stored_bytes(root), 300)

    def test_actual_scan_counts_final_file_after_transient_rename(self):
        root = self._tempdir()
        old = root / 'old.partial'
        final = root / 'final.json'
        old.write_bytes(b'x' * 5000)
        real_stat = os.stat
        injected = {'done': False}
        def flaky_stat(path, *args, **kwargs):
            if not injected['done'] and Path(path) == old:
                injected['done'] = True
                os.replace(old, final)
            return real_stat(path, *args, **kwargs)
        with patch('os.stat', side_effect=flaky_stat):
            total = native_process.stored_bytes(root)
        self.assertEqual(total, 5000)
        self.assertTrue(final.exists())
        self.assertFalse(old.exists())

    def test_persistent_instability_raises_not_undercounts(self):
        root = self._tempdir()
        with patch.object(native_process, '_scan_bytes',
                          side_effect=FileNotFoundError(errno.ENOENT, 'unstable', 'x')):
            with self.assertRaises(LabError) as caught:
                native_process.stored_bytes(root)
        self.assertEqual(caught.exception.code, 'resource_exhausted')

    def test_permission_error_bubbles(self):
        root = self._tempdir()
        with patch.object(native_process, '_scan_bytes',
                          side_effect=PermissionError(errno.EACCES, 'denied', 'x')):
            with self.assertRaises(PermissionError):
                native_process.stored_bytes(root)


if __name__ == '__main__':
    unittest.main()
