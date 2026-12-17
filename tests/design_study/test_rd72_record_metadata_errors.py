"""Refuse a path when no-follow metadata fails but the file is still there.

The absence codes shared with Path.exists are ENOENT, ENOTDIR, EBADF, ELOOP,
and Windows errors 21, 123, and 1921. Injecting those only into the
non-following query must keep the original exception and must not read the
file. The same codes on both the following and non-following queries stay in
the historical categories. Winerror values are an in-process stand-in, not a
claim that this host is Windows.
"""

import errno
import hashlib
import os
from pathlib import Path
import stat
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.record_io import artifact_bytes, local_path


ABSENCE = (
    ("ENOENT", errno.ENOENT, None),
    ("ENOTDIR", errno.ENOTDIR, None),
    ("EBADF", errno.EBADF, None),
    ("ELOOP", errno.ELOOP, None),
    ("winerror-21", 0, 21),
    ("winerror-123", 0, 123),
    ("winerror-1921", 0, 1921),
)


def absence_error(errno_number: int, winerror: int | None) -> OSError:
    if winerror is None:
        return OSError(errno_number, "injected nofollow metadata failure")
    error = OSError(errno_number, f"injected windows metadata failure {winerror}")
    error.winerror = winerror
    return error


class RecordMetadataErrorTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="rd72-g153-")
        self.addCleanup(temporary.cleanup)
        self.sandbox = Path(temporary.name)
        self.root = self.sandbox / "study"
        self.outside = self.sandbox / "outside"
        (self.root / "sub").mkdir(parents=True)
        self.outside.mkdir()
        self.note = self.root / "sub" / "note.txt"
        self.payload = b"A\r\r\nB"
        self.note.write_bytes(self.payload)
        (self.root / "file-parent").write_bytes(b"not-a-directory")
        (self.outside / "target.txt").write_bytes(b"outside-bytes")

    def _patch_stat(self, target: Path, *, nofollow_only: bool, factory):
        real_stat = os.stat

        def injected(path, *, follow_symlinks=True):
            if Path(path) == target and not (nofollow_only and follow_symlinks):
                raise factory()
            return real_stat(path, follow_symlinks=follow_symlinks)

        return patch("os.stat", injected)

    def _patch_open(self, opened: list[Path]):
        real_open = Path.open

        def spy(path, mode="r", buffering=-1, encoding=None, errors=None, newline=None):
            opened.append(path)
            return real_open(path, mode, buffering, encoding, errors, newline)

        return patch.object(Path, "open", spy)

    def _assert_original_refusal(self, relative: str, target: Path, errno_number: int, winerror: int | None) -> None:
        sample = absence_error(errno_number, winerror)
        for entry in ("local_path", "artifact_bytes"):
            with self.subTest(entry=entry):
                holder: list[OSError] = []

                def factory(holder: list[OSError] = holder) -> OSError:
                    error = absence_error(errno_number, winerror)
                    holder.append(error)
                    return error

                opened: list[Path] = []
                with self._patch_stat(target, nofollow_only=True, factory=factory), self._patch_open(opened):
                    with self.assertRaises(OSError) as caught:
                        if entry == "local_path":
                            local_path(self.root, relative)
                        else:
                            artifact_bytes(self.root, relative, 64)
                self.assertIs(caught.exception, holder[-1])
                self.assertEqual(type(caught.exception), type(sample))
                self.assertEqual(caught.exception.errno, sample.errno)
                self.assertEqual(getattr(caught.exception, "winerror", None), winerror)
                self.assertFalse(isinstance(caught.exception, StudyError))
                self.assertEqual(opened, [])
                self.assertEqual(self.note.read_bytes(), self.payload)

    def test_nofollow_absence_on_an_existing_file_is_refused_and_unread(self) -> None:
        for name, errno_number, winerror in ABSENCE:
            with self.subTest(error=name):
                self._assert_original_refusal("sub/note.txt", self.note, errno_number, winerror)

    def test_nofollow_absence_on_an_existing_directory_is_refused_and_unread(self) -> None:
        directory = self.root / "sub"
        self._assert_original_refusal("sub/note.txt", directory, errno.ENOENT, None)
        self.assertEqual(self.note.read_bytes(), self.payload)

    def test_both_queries_failing_keeps_the_historical_category_and_does_not_read(self) -> None:
        for name, errno_number, winerror in ABSENCE:
            with self.subTest(error=name):
                holder: list[BaseException] = []

                def factory(holder: list[BaseException] = holder) -> OSError:
                    error = absence_error(errno_number, winerror)
                    holder.append(error)
                    return error

                opened: list[Path] = []
                with self._patch_stat(self.note, nofollow_only=False, factory=factory), self._patch_open(opened):
                    if name in {"ELOOP", "winerror-1921"}:
                        with self.assertRaises(RuntimeError) as caught:
                            local_path(self.root, "sub/note.txt")
                        self.assertEqual(str(caught.exception), "Symlink loop from None")
                        with self.assertRaises(RuntimeError) as again:
                            artifact_bytes(self.root, "sub/note.txt", 64)
                        self.assertEqual(str(again.exception), "Symlink loop from None")
                    else:
                        found = local_path(self.root, "sub/note.txt")
                        self.assertEqual(found, self.note)
                        with self.assertRaises(OSError) as caught:
                            artifact_bytes(self.root, "sub/note.txt", 64)
                        self.assertIs(caught.exception, holder[-1])
                        self.assertEqual(caught.exception.errno, errno_number)
                        self.assertEqual(getattr(caught.exception, "winerror", None), winerror)
                self.assertEqual(opened, [])
        self.assertEqual(self.note.read_bytes(), self.payload)
        self.assertTrue(self.note.is_file())

    def test_ordinary_missing_target_is_not_a_refusal_and_is_not_created(self) -> None:
        missing = self.root / "sub" / "absent.txt"
        found = local_path(self.root, "sub/absent.txt")
        self.assertEqual(found, missing)
        self.assertFalse(missing.exists())
        with self.assertRaises(FileNotFoundError) as caught:
            artifact_bytes(self.root, "sub/absent.txt", 64)
        self.assertEqual(caught.exception.errno, errno.ENOENT)
        self.assertFalse(missing.exists())
        self.assertNotEqual(found, self.note)

    def test_existing_chain_keeps_one_lstat_and_distinct_newline_bytes(self) -> None:
        relative = "sub/note.txt"
        seen: list[Path] = []
        real_lstat = Path.lstat

        def counting_lstat(path: Path):
            seen.append(path)
            return real_lstat(path)

        with (patch.object(Path, "exists", side_effect=AssertionError("exists")),
              patch.object(Path, "is_symlink", side_effect=AssertionError("is_symlink")),
              patch.object(Path, "lstat", counting_lstat)):
            self.assertEqual(local_path(self.root, relative), self.note)
            self.assertEqual(local_path(self.root, relative), self.note)
        self.assertEqual(seen, [self.root / "sub", self.note] * 2)

        hashes = []
        for payload in (b"A\nB", b"A\r\nB", b"A\r\r\nB"):
            self.note.write_bytes(payload)
            artifact, data = artifact_bytes(self.root, relative, 16)
            self.assertEqual(data, payload)
            self.assertEqual(artifact.sha256, hashlib.sha256(payload).hexdigest())
            hashes.append(artifact.sha256)
        self.assertEqual(len(set(hashes)), 3)
        self.assertTrue(self.note.resolve().is_relative_to(self.root.resolve()))

    def test_refusal_does_not_cache_or_change_bytes_seen_by_the_next_read(self) -> None:
        relative = "sub/note.txt"
        self.note.write_bytes(b"AAAA")
        holder: list[OSError] = []

        def factory() -> OSError:
            error = absence_error(errno.ENOENT, None)
            holder.append(error)
            return error

        opened: list[Path] = []
        with self._patch_stat(self.note, nofollow_only=True, factory=factory), self._patch_open(opened):
            with self.assertRaises(FileNotFoundError) as caught:
                artifact_bytes(self.root, relative, 16)
        self.assertIs(caught.exception, holder[-1])
        self.assertEqual(opened, [])
        self.assertEqual(self.note.read_bytes(), b"AAAA")
        artifact, data = artifact_bytes(self.root, relative, 16)
        self.assertEqual(data, b"AAAA")
        self.note.write_bytes(b"BBBB")
        again, again_data = artifact_bytes(self.root, relative, 16)
        self.assertEqual(again_data, b"BBBB")
        self.assertNotEqual(artifact.sha256, again.sha256)

    def test_permission_and_io_errors_propagate_without_reading(self) -> None:
        for number, exception_type in ((errno.EACCES, PermissionError), (errno.EIO, OSError)):
            with self.subTest(errno=number):
                opened: list[Path] = []

                def factory(number: int = number) -> OSError:
                    return OSError(number, "injected posix metadata failure")

                with self._patch_stat(self.note, nofollow_only=True, factory=factory), self._patch_open(opened):
                    with self.assertRaises(exception_type) as caught:
                        artifact_bytes(self.root, "sub/note.txt", 16)
                self.assertEqual(caught.exception.errno, number)
                self.assertFalse(isinstance(caught.exception, StudyError))
                self.assertEqual(opened, [])
        self.assertEqual(self.note.read_bytes(), self.payload)

    def test_real_symlink_is_rejected_without_reading_the_target(self) -> None:
        link = self.root / "sub" / "link.txt"
        link.symlink_to(self.outside / "target.txt")
        opened: list[Path] = []
        with self._patch_open(opened):
            for relative in ("sub/link.txt", "sub/link.txt/child.txt"):
                with self.subTest(relative=relative):
                    with self.assertRaises(StudyError) as caught:
                        local_path(self.root, relative)
                    self.assertEqual(
                        (caught.exception.code, caught.exception.path, caught.exception.reason),
                        (ErrorCode.INPUT, relative, "links/reparse points are not local evidence"),
                    )
        self.assertEqual(opened, [])
        self.assertEqual((self.outside / "target.txt").read_bytes(), b"outside-bytes")
        broken = self.root / "broken"
        broken.symlink_to("missing-target")
        with self.assertRaises(StudyError) as caught:
            local_path(self.root, "broken")
        self.assertEqual(caught.exception.reason, "links/reparse points are not local evidence")

    def test_simulated_reparse_attribute_is_rejected_without_reading(self) -> None:
        real_lstat = Path.lstat

        def reparse(path: Path):
            info = real_lstat(path)
            if path == self.note:
                return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
            return info

        opened: list[Path] = []
        with patch.object(Path, "lstat", reparse), self._patch_open(opened):
            with self.assertRaises(StudyError) as caught:
                artifact_bytes(self.root, "sub/note.txt", 16)
        self.assertEqual(caught.exception.reason, "links/reparse points are not local evidence")
        self.assertEqual(opened, [])
        self.assertEqual(self.note.read_bytes(), self.payload)

    def test_parent_file_returns_the_child_and_does_not_read_the_parent(self) -> None:
        parent = self.root / "file-parent"
        opened: list[Path] = []
        with self._patch_open(opened):
            found = local_path(self.root, "file-parent/child.txt")
            self.assertEqual(found, parent / "child.txt")
            with self.assertRaises(NotADirectoryError) as caught:
                artifact_bytes(self.root, "file-parent/child.txt", 16)
        self.assertEqual(caught.exception.errno, errno.ENOTDIR)
        self.assertEqual(opened, [])
        self.assertEqual(parent.read_bytes(), b"not-a-directory")
        self.assertFalse((parent / "child.txt").exists())

    def test_null_byte_and_illegal_relatives_do_not_open_the_file(self) -> None:
        opened: list[Path] = []
        with self._patch_open(opened):
            with self.assertRaises(ValueError) as caught:
                artifact_bytes(self.root, "sub/\x00note.txt", 16)
            self.assertEqual(str(caught.exception), "embedded null byte")
            with patch("os.stat", side_effect=AssertionError("metadata")):
                for relative in ("", "..", "sub/../note.txt", "sub\\note.txt"):
                    with self.subTest(relative=relative):
                        with self.assertRaises(StudyError) as caught:
                            local_path(self.root, relative)
                        self.assertEqual(caught.exception.reason, "local relative path without traversal required")
        self.assertEqual(opened, [])
        self.assertEqual(self.note.read_bytes(), self.payload)


if __name__ == "__main__":
    unittest.main()
