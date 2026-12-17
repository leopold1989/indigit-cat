import hashlib
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch

from tools.qa.rd72_reference import MAX_DATA_ROWS, MAX_TABLE_BYTES, load_table


class Rd72ReferenceTests(unittest.TestCase):
    def test_unreadable_file_has_a_bounded_diagnostic(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "savings.csv"
            path.touch()
            with patch.object(Path, "open", side_effect=PermissionError(13, "private system detail")):
                table = load_table(path, ("saving_W",))
            self.assertIsNone(table.sha256)
            self.assertEqual(table.rows, {})
            self.assertEqual(table.issues, [{"file": "savings.csv", "line": None, "code": "input_io",
                                             "reason": "cannot read reference file", "errno": 13}])

    def test_digest_and_values_use_one_bounded_read(self):
        data = b"candidate_id,scenario_id,saving_W\r\nlighter,flat,44\r\n"
        with TemporaryDirectory() as root:
            path = Path(root) / "savings.csv"
            path.write_bytes(data)
            with io.BytesIO(data) as snapshot:
                stream = MagicMock()
                stream.__enter__.return_value.read = Mock(wraps=snapshot.read)
                with patch.object(Path, "open", return_value=stream) as opened:
                    table = load_table(path, ("saving_W",))
            opened.assert_called_once_with("rb")
            stream.__enter__.return_value.read.assert_called_once_with(MAX_TABLE_BYTES + 1)
            self.assertEqual(table.sha256, hashlib.sha256(data).hexdigest())
            self.assertEqual(table.rows, {("lighter", "flat"): {"line": 2, "saving_W": 44.0}})
            self.assertEqual(table.issues, [])

    def test_too_many_records_cannot_hide_duplicate_after_the_limit(self):
        data = (b"candidate_id,scenario_id,saving_W\nlighter,flat,44\n" + b"\n" * MAX_DATA_ROWS
                + b"lighter,flat,99\n")
        with TemporaryDirectory() as root:
            path = Path(root) / "savings.csv"
            path.write_bytes(data)
            table = load_table(path, ("saving_W",))
            self.assertEqual(table.sha256, hashlib.sha256(data).hexdigest())
            self.assertEqual(table.rows, {})
            self.assertEqual(table.issues[0]["code"], "row_limit")
