import errno
import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from stat import S_IFDIR, S_IFLNK, S_IFREG
from unittest.mock import Mock, patch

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

    def test_scan_counts_nested_and_hidden_files(self):
        root = self._tempdir()
        nested = root / '.hidden' / 'nested'
        nested.mkdir(parents=True)
        (root / 'final').write_bytes(b'x' * 2)
        (nested / 'unfinished.partial').write_bytes(b'y' * 5)
        self.assertEqual(native_process.stored_bytes(root), 7)

    def test_scan_stats_growing_file_after_enumeration(self):
        root = self._tempdir()
        growing = root / 'growing.partial'
        growing.write_bytes(b'x' * 3)
        real_stat = os.stat
        injected = {'done': False}
        def grow_file(path, *args, **kwargs):
            if not injected['done'] and Path(path) == growing:
                injected['done'] = True
                with growing.open('ab') as stream:
                    stream.write(b'y' * 7)
            return real_stat(path, *args, **kwargs)
        with patch('os.stat', side_effect=grow_file):
            self.assertEqual(native_process.stored_bytes(root), 10)
        self.assertTrue(injected['done'])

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

    def test_actual_scan_retries_after_directory_rename(self):
        root = self._tempdir()
        old = root / 'old-directory'
        final = root / 'final-directory'
        old.mkdir()
        (old / 'journal').write_bytes(b'x' * 5000)
        real_scandir = os.scandir
        injected = {'done': False}
        def scan(path):
            if not injected['done'] and Path(path) == old:
                injected['done'] = True
                os.rename(old, final)
            return real_scandir(path)
        with patch('os.scandir', side_effect=scan):
            self.assertEqual(native_process.stored_bytes(root), 5000)
        self.assertTrue(injected['done'])
        self.assertTrue((final / 'journal').exists())
        self.assertFalse(old.exists())

    def test_scan_counts_file_links_and_junctions_but_not_directory_symlinks(self):
        root = self._tempdir()
        nested = root / 'nested'
        file_link = root / 'file-link'
        directory_link = root / 'directory-link'
        junction = root / 'junction'
        data = nested / 'data'
        junction_data = junction / 'data'
        def entry(path):
            item = Mock()
            item.path = str(path)
            return item
        nested_entry = entry(nested)
        file_link_entry = entry(file_link)
        directory_link_entry = entry(directory_link)
        junction_entry = entry(junction)
        data_entry = entry(data)
        junction_data_entry = entry(junction_data)
        entries = {str(root): [nested_entry, file_link_entry, directory_link_entry, junction_entry],
                   str(nested): [data_entry], str(junction): [junction_data_entry]}
        states = {str(nested): (S_IFDIR, 0), str(file_link): (S_IFREG, 3),
                  str(directory_link): (S_IFDIR, 0), str(junction): (S_IFDIR, 0),
                  str(data): (S_IFREG, 4), str(junction_data): (S_IFREG, 6)}
        scanned = []
        @contextmanager
        def scan(path):
            scanned.append(path)
            yield iter(entries[path])
        def stat(path):
            mode, size = states[path]
            return os.stat_result((mode, 0, 0, 0, 0, 0, size, 0, 0, 0))
        def lstat(path):
            mode = {str(nested): S_IFDIR, str(directory_link): S_IFLNK, str(junction): S_IFDIR}[path]
            return os.stat_result((mode, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        with patch('os.scandir', side_effect=scan), patch('os.stat', side_effect=stat) as stat_calls, \
                patch('os.lstat', side_effect=lstat) as lstat_calls:
            self.assertEqual(native_process.stored_bytes(root), 13)
        self.assertEqual(scanned, [str(root), str(junction), str(nested)])
        self.assertEqual({call.args[0] for call in stat_calls.call_args_list}, set(states))
        self.assertEqual({call.args[0] for call in lstat_calls.call_args_list},
                         {str(nested), str(directory_link), str(junction)})

    def test_scan_retries_if_directory_changes_type(self):
        root = self._tempdir()
        changing = root / 'changing'
        changing.write_bytes(b'x' * 5)
        real_stat = os.stat
        injected = {'done': False}
        def stat(path, *args, **kwargs):
            if not injected['done'] and Path(path) == changing:
                injected['done'] = True
                return os.stat_result((S_IFDIR, 0, 0, 0, 0, 0, 0, 0, 0, 0))
            return real_stat(path, *args, **kwargs)
        with patch('os.stat', side_effect=stat):
            self.assertEqual(native_process.stored_bytes(root), 5)
        self.assertTrue(injected['done'])

    def test_scan_preserves_bytes_at_two_gib_boundary(self):
        root = self._tempdir()
        item = Mock()
        item.path = str(root / 'large')
        @contextmanager
        def scan(_path):
            yield iter([item])
        def state(size):
            return os.stat_result((S_IFREG, 0, 0, 0, 0, 0, size, 0, 0, 0))
        with patch('os.scandir', side_effect=scan), patch('os.stat') as stat:
            for size in (2147483648, 2147483649):
                stat.return_value = state(size)
                self.assertEqual(native_process.stored_bytes(root), size)

    def test_nested_directory_permission_error_does_not_undercount(self):
        root = self._tempdir()
        denied = root / 'denied'
        denied.mkdir()
        real_scandir = os.scandir
        def scan(path):
            if Path(path) == denied:
                raise PermissionError(errno.EACCES, 'denied', str(path))
            return real_scandir(path)
        with patch('os.scandir', side_effect=scan):
            with self.assertRaises(PermissionError):
                native_process.stored_bytes(root)

    def test_missing_root_fails_closed(self):
        root = self._tempdir() / 'missing'
        with self.assertRaises(LabError) as caught:
            native_process.stored_bytes(root)
        self.assertEqual(caught.exception.code, 'resource_exhausted')
        self.assertIn('path missing', caught.exception.message)

    def test_file_root_fails_closed(self):
        root = self._tempdir() / 'not-a-directory'
        root.write_bytes(b'data')
        with self.assertRaises(NotADirectoryError):
            native_process.stored_bytes(root)

    def test_persistent_instability_raises_not_undercounts(self):
        root = self._tempdir()
        with patch('tools.mcp_lab.native_process_storage._scan_bytes',
                          side_effect=FileNotFoundError(errno.ENOENT, 'unstable', 'x')):
            with self.assertRaises(LabError) as caught:
                native_process.stored_bytes(root)
        self.assertEqual(caught.exception.code, 'resource_exhausted')

    def test_permission_error_bubbles(self):
        root = self._tempdir()
        with patch('tools.mcp_lab.native_process_storage._scan_bytes',
                          side_effect=PermissionError(errno.EACCES, 'denied', 'x')):
            with self.assertRaises(PermissionError):
                native_process.stored_bytes(root)


if __name__ == '__main__':
    unittest.main()
