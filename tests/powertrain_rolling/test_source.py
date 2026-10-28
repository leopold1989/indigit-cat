import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools.powertrain_rolling.source import archive, digest, hull, inside, interpolate, literal, write_json, xlsx_rows
from tools.powertrain_rolling.__main__ import rate_oracle, table


class SourceTests(unittest.TestCase):
    def test_non_square_literal_orientation_and_tokens(self):
        result = literal("% header\nengine.q = [1 2 3; 4e-3 5.0 6];", "engine.q")
        self.assertEqual(result["values"], [[1, 2, 3], [.004, 5, 6]])
        self.assertEqual(result["raw_tokens"][1][0], "4e-3")
        self.assertEqual(result["line"], 2)

    def test_no_expression_or_code_execution(self):
        for expression in ("1 system('x')", "1*2", "NaN", "Inf", "1e999"):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                literal("engine.q = [" + expression + "];", "engine.q")

    def test_duplicate_assignment_rejected(self):
        with self.assertRaises(ValueError):
            literal("engine.q=[1]; engine.q=[2];", "engine.q")

    def test_convex_support_is_not_extrapolation(self):
        p = hull([(1, 0), (2, 0), (2, 2), (1, 2), (1.5, 1)])
        self.assertTrue(inside(p, (1.5, 1)))
        self.assertTrue(inside(p, (1, 0)))
        self.assertFalse(inside(p, (.99, 0)))
        with self.assertRaises(ValueError):
            hull([(1, 1), (1, 1)])

    def test_curve_domain_no_clamp(self):
        self.assertEqual(interpolate([1, 3], [4, 8], 2), 6)
        for x in (.99, 3.01, float("nan")):
            with self.assertRaises(ValueError):
                interpolate([1, 3], [4, 8], x)

    def test_source_bytes_and_zip_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "source.zip"
            p.write_bytes(b"not the fixed archive")
            with self.assertRaisesRegex(ValueError, "SourceIdentityMismatch"):
                archive(p, 1, "0" * 64)
            payload = io.BytesIO()
            with zipfile.ZipFile(payload, "w") as z:
                z.writestr("../escape", "data")
            data = payload.getvalue()
            p.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "unsafe ZIP member"):
                archive(p, len(data), digest(data))

    def test_write_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.json"
            write_json(p, {"value": 1})
            with self.assertRaises(FileExistsError):
                write_json(p, {"value": 2})
            self.assertEqual(json.loads(p.read_text()), {"value": 1})

    def test_xlsx_literal_cell_location(self):
        memory = io.BytesIO()
        with zipfile.ZipFile(memory, "w") as z:
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="7"><c r="C7"><v>0.12549293981919707</v></c></row></sheetData></worksheet>')
        self.assertEqual(xlsx_rows(memory.getvalue(), "xl/worksheets/sheet1.xml"), [(7, {"C7": "0.12549293981919707"})])

    def test_direct_rate_oracle_uses_rate_not_bsfc(self):
        d = {"fuelModel": {"directRate": {"speedAxisRadS": [100, 200], "torqueAxisNm": [20, 40, 60],
                                             "fuelRateKgS": [.001, .002, .004, .003, .005, .009]}}}
        self.assertAlmostEqual(rate_oracle(d, 150, 30), .00275, places=15)
        with self.assertRaises(ValueError):
            rate_oracle(d, 99, 30)

    def test_csv_preamble_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.csv"
            p.write_text('# descriptor={"id":1}\n# configuration={"v":2}\ntime_s\n0\n', encoding="utf-8")
            self.assertEqual(table(p), ({"id": 1}, {"v": 2}, [{"time_s": "0"}]))
            p.write_text('{}\n{}\ntime_s\n0\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                table(p)


if __name__ == "__main__":
    unittest.main()
