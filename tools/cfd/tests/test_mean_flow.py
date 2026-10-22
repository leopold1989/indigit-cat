"""Software tests with self-written, assumed DAT fixtures; no validation data."""

import importlib
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "mean_flow.py"
VARIABLES = ('VARIABLES = "x (m)", "y (m)", "z (m)", "u_mean (m/s)", '
             '"w_mean (m/s)", "RMS_u_prime (m/s)", "RMS_w_prime (m/s)", '
             '"velocity_magnitude (m/s)"')
# Source axes run backwards; z varies fastest, as in the pinned source.
ROWS = [
    "7 0 5 -9999 -9999 -9999 -9999 -9999",
    "7 0 2 13 -3 0.1 0.2 13.34",
    "3 0 5 -17 4 0.1 0.2 17.46",
    "3 0 2 0 0 0.1 0.2 0",
    "1 0 5 19 -5 0.1 0.2 19.65",
    "1 0 2 -11 2 0.1 0.2 11.18",
]


def fixture(rows=None, zone='ZONE T="assumed._1", I=2, J=3, K=1'):
    return '\n'.join(['TITLE = "assumed"', VARIABLES, zone,
                      *(ROWS if rows is None else rows)]) + '\n'


class MeanFlowTests(unittest.TestCase):
    def setUp(self):
        self.flow = importlib.import_module("tools.cfd.mean_flow")

    def test_reorders_grid_and_preserves_zero_reverse_mask(self):
        value = self.flow.parse_dat(fixture())
        self.assertEqual(set(value), {"x", "z", "u", "w", "valid", "y_m"})
        self.assertEqual(value["x"], [1, 3, 7])
        self.assertEqual(value["z"], [2, 5])
        self.assertEqual(value["y_m"], 0)
        self.assertEqual(value["u"], [-11, 0, 13, 19, -17, None])
        self.assertEqual(value["w"], [2, 0, -3, -5, 4, None])
        self.assertEqual(value["valid"], [True, True, True, True, True, False])
        self.assertTrue(all(type(flag) is bool for flag in value["valid"]))

    def test_rejects_bad_headers_and_dimensions(self):
        changes = [
            fixture().replace('TITLE = "assumed"', 'TITLE assumed'),
            fixture().replace('"x (m)"', '"x (mm)"'),
            fixture().replace('"u_mean (m/s)", "w_mean (m/s)"',
                              '"w_mean (m/s)", "u_mean (m/s)"'),
            fixture().replace('"velocity_magnitude (m/s)"', '"extra"'),
            fixture(zone='ZONE I=2, J=3, K=1, DATAPACKING=BLOCK'),
            fixture(zone='ZONE T="assumed", I=0, J=3, K=1'),
            fixture(zone='ZONE T="assumed", I=2, J=3, K=2'),
            fixture(zone='ZONE T="assumed", I=3, J=3, K=1'),
            fixture(zone='ZONE T="assumed", I=1, J=6, K=1'),
        ]
        for text in changes:
            with self.subTest(text=text[:220]), self.assertRaises(ValueError):
                self.flow.parse_dat(text)

    def test_rejects_duplicate_missing_and_nonrectangular_coordinates(self):
        for rows in (ROWS[:-1], ROWS + [ROWS[0]], [ROWS[0], *ROWS[0:5]],
                     [ROWS[0].replace("7 0 5", "9 0 5"), *ROWS[1:]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.flow.parse_dat(fixture(rows))

    def test_rejects_nonfinite_and_malformed_numbers_in_every_column(self):
        for column in range(8):
            for token in ("NaN", "Inf", "-Infinity", "1e999", "invalid"):
                row = ROWS[1].split()
                row[column] = token
                with self.subTest(column=column, token=token), self.assertRaises(ValueError):
                    self.flow.parse_dat(fixture([ROWS[0], ' '.join(row), *ROWS[2:]]))

    def test_rejects_partial_sentinel_in_any_velocity_column(self):
        for column in range(3, 8):
            row = ROWS[1].split()
            row[column] = "-9999"
            with self.subTest(column=column), self.assertRaises(ValueError):
                self.flow.parse_dat(fixture([ROWS[0], ' '.join(row), *ROWS[2:]]))

    def test_rejects_nonzero_plane_and_wrong_column_counts(self):
        for row in (ROWS[1].replace("7 0 2", "7 1 2"),
                    ' '.join(ROWS[1].split()[:-1]), ROWS[1] + " 8"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.flow.parse_dat(fixture([ROWS[0], row, *ROWS[2:]]))

    def test_rejects_empty_nul_and_extra_content(self):
        for text in ("", "\n", fixture() + "ZONE I=2, J=3, K=1\n",
                     fixture().replace("assumed", "assu\x00med"), fixture() + "garbage\n"):
            with self.subTest(text=text[:80]), self.assertRaises(ValueError):
                self.flow.parse_dat(text)

    def test_enforces_byte_line_and_point_limits(self):
        for text in (" " * (12 * 1024 * 1024 + 1),
                     fixture().replace('TITLE = "assumed"', 'TITLE = "' + "a" * 504 + '"'),
                     fixture(zone='ZONE T="assumed", I=265, J=567, K=1')):
            with self.subTest(length=len(text)), self.assertRaises(ValueError):
                self.flow.parse_dat(text)
        # A physical header of exactly 512 ASCII bytes remains admissible.
        text = fixture().replace('TITLE = "assumed"', 'TITLE = "' + "a" * 502 + '"')
        self.assertEqual(self.flow.parse_dat(text)["u"], [-11, 0, 13, 19, -17, None])

    def test_extract_rejects_unregistered_bytes_without_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "assumed.dat"
            source.write_text(fixture(), encoding="ascii")
            with self.assertRaises(ValueError):
                self.flow.extract(source, root / "absent")
            self.assertFalse((root / "absent").exists())

    def test_cli_wrong_hash_exits_two_without_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "assumed.dat"
            source.write_text(fixture(), encoding="ascii")
            result = subprocess.run([sys.executable, str(SCRIPT), "--input", str(source),
                                     "--output-dir", str(root / "absent")],
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("SHA256", result.stderr)
            self.assertFalse((root / "absent").exists())

    def test_admitted_extract_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "assumed.dat"
            source.write_text(fixture(), encoding="ascii")
            output = root / "existing"
            output.mkdir()
            (output / "flow.json").write_bytes(b"keep-flow")
            (output / "COMPLETE").write_bytes(b"keep-marker")
            # Admit only this assumed fixture in-process so the real output
            # collision branch runs. Production CLI admission stays pinned.
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            with patch.dict(self.flow.SOURCE, {"sha256": digest}):
                with self.assertRaises(FileExistsError) as collision:
                    self.flow.extract(source, output)
            self.assertEqual(collision.exception.filename, str(output))
            self.assertEqual({path.name: path.read_bytes() for path in output.iterdir()},
                             {"flow.json": b"keep-flow", "COMPLETE": b"keep-marker"})

    def test_cli_has_no_hash_bypass(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "absent"
            result = subprocess.run([sys.executable, str(SCRIPT), "--input", "assumed.dat",
                                     "--output-dir", str(output), "--skip-hash"],
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
