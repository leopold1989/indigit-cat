"""A readable record must stay closed if either metadata query fails."""

import errno
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study.record_io import artifact_bytes, document


class RecordRefusalTests(unittest.TestCase):
    relative = "case/record.json"
    data = b'{"ok":true}\n'

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / self.relative
        self.file.parent.mkdir()
        self.file.write_bytes(self.data)

    def test_readable_record(self):
        self.assertEqual(artifact_bytes(self.root, self.relative, len(self.data))[1], self.data)
        self.assertEqual(document(self.root, self.relative), {"ok": True})
        self.assertEqual(self.file.read_bytes(), self.data)

    def check_refusal(self, follow, code, winerror=None):
        real_stat = Path.stat
        for target, read in ((self.file.parent, artifact_bytes), (self.file, document)):
            with self.subTest(reader=read.__name__, follow=follow, errno=code, winerror=winerror):
                error = OSError(code, "metadata unavailable")
                if winerror is not None:
                    error.winerror = winerror

                def stat(path, *, follow_symlinks=True):
                    if path == target and follow_symlinks == follow:
                        raise error
                    return real_stat(path, follow_symlinks=follow_symlinks)

                with (patch.object(Path, "stat", stat),
                      patch.object(Path, "open", side_effect=AssertionError("unexpected open")) as opened):
                    target.stat(follow_symlinks=not follow)
                    with self.assertRaises(type(error)) as caught:
                        read(self.root, self.relative, len(self.data))
                    self.assertIs(caught.exception, error)
                    opened.assert_not_called()
                self.assertEqual(self.file.read_bytes(), self.data)

    def test_nonfollowing_failure(self):
        for code in (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP):
            self.check_refusal(False, code)
        for winerror in (21, 123, 1921):
            self.check_refusal(False, 0, winerror)

    def test_following_failure(self):
        for code in (errno.EACCES, errno.EIO):
            self.check_refusal(True, code)
        for winerror in (2, 3, 5, 32, 87, 4390):
            self.check_refusal(True, 0, winerror)
