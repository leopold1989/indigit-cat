"""One non-following lstat per evidence-path component, with live rechecks."""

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


class RecordLocalPathTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="rd72-g143-")
        self.addCleanup(temporary.cleanup)
        self.sandbox = Path(temporary.name)
        self.root = self.sandbox / "study"
        self.outside = self.sandbox / "outside"
        (self.root / "sub" / "nested").mkdir(parents=True)
        self.outside.mkdir()
        self.note = self.root / "sub" / "nested" / "note.txt"
        self.note.write_bytes(b"AAAA")
        (self.root / "sub" / "leaf.txt").write_bytes(b"leaf")
        (self.root / "file-parent").write_bytes(b"not-a-directory")
        (self.outside / "target.txt").write_bytes(b"outside-bytes")

    def test_real_chain_returns_the_file_without_exists_or_is_symlink(self) -> None:
        relative = "sub/nested/note.txt"
        seen: list[Path] = []
        real_lstat = Path.lstat

        def counting_lstat(path: Path):
            seen.append(path)
            return real_lstat(path)

        with (patch.object(Path, "exists", side_effect=AssertionError("exists")),
              patch.object(Path, "is_symlink", side_effect=AssertionError("is_symlink")),
              patch.object(Path, "lstat", counting_lstat)):
            found = local_path(self.root, relative)
            again = local_path(self.root, relative)
        self.assertEqual(found, self.note)
        self.assertEqual(again, self.note)
        self.assertEqual(seen, [self.root / "sub", self.root / "sub" / "nested", self.note] * 2)
        artifact, data = artifact_bytes(self.root, relative, 16)
        self.assertEqual(data, b"AAAA")
        self.assertEqual(artifact.path, relative)
        self.assertEqual(artifact.size_bytes, 4)
        self.assertEqual(artifact.sha256, hashlib.sha256(b"AAAA").hexdigest())

    def test_missing_final_and_middle_components_return_the_new_path(self) -> None:
        final = local_path(self.root, "sub/nested/absent.txt")
        middle = local_path(self.root, "sub/absent/leaf.txt")
        self.assertEqual(final, self.root / "sub" / "nested" / "absent.txt")
        self.assertEqual(middle, self.root / "sub" / "absent" / "leaf.txt")
        self.assertFalse(final.exists())
        self.assertFalse(middle.exists())

    def test_repeated_separators_keep_the_collapsed_path(self) -> None:
        self.assertEqual(local_path(self.root, "sub//nested/note.txt"), self.note)
        self.assertEqual(local_path(self.root, "sub///nested///note.txt"), self.note)
        self.assertEqual(local_path(self.root, "sub/nested/"), self.note.parent)
        self.assertEqual(local_path(self.root, "sub/nested//"), self.note.parent)

    def test_parent_regular_file_is_returned_and_is_not_a_link_error(self) -> None:
        found = local_path(self.root, "file-parent/child.txt")
        self.assertEqual(found, self.root / "file-parent" / "child.txt")
        self.assertTrue((self.root / "file-parent").is_file())
        self.assertFalse(found.exists())

    def test_broken_outside_and_interior_links_are_rejected(self) -> None:
        (self.root / "broken").symlink_to("missing-target")
        (self.root / "outside-link").symlink_to(self.outside / "target.txt")
        (self.root / "sub" / "inner-link").symlink_to("leaf.txt")
        (self.root / "sub" / "mid-link").symlink_to(self.outside / "target.txt")
        for relative in ("broken", "broken/leaf.txt", "outside-link", "sub/inner-link", "sub/mid-link/leaf.txt"):
            with self.subTest(relative=relative):
                with self.assertRaises(StudyError) as caught:
                    local_path(self.root, relative)
                self.assertEqual((caught.exception.code, caught.exception.path, caught.exception.reason),
                                 (ErrorCode.INPUT, relative, "links/reparse points are not local evidence"))

    def test_illegal_and_empty_relatives_do_not_query_metadata(self) -> None:
        relatives = ("", ".", "..", "sub/../nested/note.txt", "sub/./note.txt", "sub\\note.txt",
                     "/tmp/not-ours", "C:note.txt", "C:/note.txt")
        with patch("os.stat", side_effect=AssertionError("metadata")):
            for relative in relatives:
                with self.subTest(relative=relative):
                    with self.assertRaises(StudyError) as caught:
                        local_path(self.root, relative)
                    self.assertEqual((caught.exception.code, caught.exception.reason),
                                     (ErrorCode.INPUT, "local relative path without traversal required"))
                    self.assertEqual(caught.exception.path, relative)

    def test_posix_permission_and_other_errors_are_not_absence(self) -> None:
        target = self.root / "sub" / "leaf.txt"
        real_stat = os.stat
        for number, exception_type in ((errno.EACCES, PermissionError), (errno.EIO, OSError)):
            with self.subTest(errno=number):
                def injected(path, *, follow_symlinks=True, number=number):
                    if Path(path) == target:
                        raise OSError(number, "injected posix metadata failure")
                    return real_stat(path, follow_symlinks=follow_symlinks)

                with patch("os.stat", injected):
                    with self.assertRaises(exception_type) as caught:
                        local_path(self.root, "sub/leaf.txt")
                self.assertEqual(caught.exception.errno, number)
                self.assertFalse(isinstance(caught.exception, StudyError))

    def test_simulated_windows_reparse_and_winerrors_differ_from_posix(self) -> None:
        self.assertEqual(os.name, "posix")
        target = self.root / "sub" / "leaf.txt"
        preserved = target.read_bytes()
        real_lstat = Path.lstat

        def reparse(path: Path):
            info = real_lstat(path)
            if path == target:
                return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
            return info

        with patch.object(Path, "lstat", reparse):
            with self.assertRaises(StudyError) as caught:
                local_path(self.root, "sub/leaf.txt")
        self.assertEqual(caught.exception.reason, "links/reparse points are not local evidence")
        self.assertEqual(target.read_bytes(), preserved)

        real_stat = os.stat
        for winerror, expected in ((21, "return"), (123, "return"), (1921, "RuntimeError")):
            with self.subTest(winerror=winerror):
                def injected(path, *, follow_symlinks=True, winerror=winerror):
                    if Path(path) == target:
                        error = OSError(0, "injected windows metadata failure")
                        error.winerror = winerror
                        raise error
                    return real_stat(path, follow_symlinks=follow_symlinks)

                with patch("os.stat", injected):
                    if expected == "return":
                        self.assertEqual(local_path(self.root, "sub/leaf.txt"), target)
                    else:
                        with self.assertRaises(RuntimeError) as caught:
                            local_path(self.root, "sub/leaf.txt")
                        self.assertEqual(str(caught.exception), "Symlink loop from None")

    def test_ignored_posix_stat_errors_still_reach_resolve(self) -> None:
        target = self.root / "sub" / "leaf.txt"
        real_stat = os.stat
        for number in (errno.EBADF, errno.ELOOP):
            with self.subTest(errno=number):
                def injected(path, *, follow_symlinks=True, number=number):
                    if Path(path) == target:
                        raise OSError(number, "injected posix absence")
                    return real_stat(path, follow_symlinks=follow_symlinks)

                with patch("os.stat", injected):
                    if number == errno.ELOOP:
                        with self.assertRaises(RuntimeError) as caught:
                            local_path(self.root, "sub/leaf.txt")
                        self.assertEqual(str(caught.exception), "Symlink loop from None")
                    else:
                        self.assertEqual(local_path(self.root, "sub/leaf.txt"), target)
        with self.assertRaises(ValueError) as caught:
            local_path(self.root, "sub/\x00leaf.txt")
        self.assertEqual(str(caught.exception), "embedded null byte")

    def test_equal_length_rewrite_and_replacement_are_seen_on_the_next_call(self) -> None:
        relative = "sub/nested/note.txt"
        first, first_bytes = artifact_bytes(self.root, relative, 16)
        self.note.write_bytes(b"BBBB")
        second, second_bytes = artifact_bytes(self.root, relative, 16)
        self.assertEqual(first_bytes, b"AAAA")
        self.assertEqual(second_bytes, b"BBBB")
        self.assertEqual(first.size_bytes, second.size_bytes)
        self.assertNotEqual(first.sha256, second.sha256)
        self.assertEqual(sorted(path.name for path in self.note.parent.iterdir()), ["note.txt"])

        replacement = self.note.parent / "replacement.txt"
        replacement.write_bytes(b"CCCC")
        os.replace(replacement, self.note)
        third, third_bytes = artifact_bytes(self.root, relative, 16)
        self.assertEqual(third_bytes, b"CCCC")
        self.assertNotEqual(third.sha256, second.sha256)
        self.assertEqual([path.name for path in self.note.parent.iterdir()], ["note.txt"])

        self.note.unlink()
        self.note.symlink_to(self.outside / "target.txt")
        with self.assertRaises(StudyError) as caught:
            local_path(self.root, relative)
        self.assertEqual(caught.exception.reason, "links/reparse points are not local evidence")

    def test_lf_crlf_and_crcrlf_bytes_stay_distinct(self) -> None:
        relative = "sub/nested/note.txt"
        payloads = (b"A\nB", b"A\r\nB", b"A\r\r\nB")
        hashes = []
        for payload in payloads:
            self.note.write_bytes(payload)
            artifact, data = artifact_bytes(self.root, relative, 16)
            self.assertEqual(data, payload)
            self.assertEqual(artifact.sha256, hashlib.sha256(payload).hexdigest())
            hashes.append(artifact.sha256)
        self.assertEqual(len(set(hashes)), 3)


if __name__ == "__main__":
    unittest.main()
