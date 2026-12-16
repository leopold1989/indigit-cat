"""Transport/pipeline checks for RD72 measurement_check ASCII-safe JSON stdout."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check"]

from tests.design_study.test_rd72_measurement_check import _base, _control, _write  # noqa: E402


def _run(path: Path, *, env: dict) -> tuple[int, bytes, bytes]:
    proc = subprocess.run(
        CLI + ["--input", str(path)],
        cwd=ROOT,
        capture_output=True,
        env=env,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


class MeasurementTransportTests(unittest.TestCase):
    def test_ascii_safe_stdout_roundtrip_matrix(self):
        encodings = ("utf-8", "ascii", "gbk")
        record_id = "合成记录甲·Ω"
        for enc in encodings:
            with self.subTest(encoding=enc):
                env = os.environ.copy()
                env.pop("PYTHONUTF8", None)
                env["PYTHONIOENCODING"] = enc
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    # exit 0 / 3 path with Chinese + unicode symbol
                    ok_path = _write(tmp_path, "ok.json", _control(record_id=record_id))
                    code, out, err = _run(ok_path, env=env)
                    self.assertEqual(err, b"")
                    self.assertTrue(out.isascii(), out[:80])
                    self.assertIn(code, {0, 3})
                    body = json.loads(out.decode("ascii"))
                    self.assertTrue(body["ok"])

                    # structure reject
                    bad = _base(
                        source_category="vehicle_coastdown_poly",
                        test_type="coastdown_poly_ABC",
                        surface_or_drum="flat_road",
                        surface_description="synthetic",
                        observed_quantity=[100, 0.5, 0.3],
                        observed_unit="ABC_tuple",
                        observed_detail="x",
                        record_id=record_id,
                    )
                    bad_path = _write(tmp_path, "bad.json", bad)
                    code, out, err = _run(bad_path, env=env)
                    self.assertEqual(err, b"")
                    self.assertEqual(code, 1)
                    self.assertTrue(out.isascii())
                    payload = json.loads(out.decode("ascii"))
                    self.assertTrue(payload["ok"])
                    self.assertEqual(payload["report"]["verdict"], "reject_structure")

                    # cannot read
                    code, out, err = _run(tmp_path / "missing.json", env=env)
                    self.assertEqual(code, 2)
                    self.assertTrue(out.isascii())
                    err_body = json.loads(out.decode("ascii"))
                    self.assertEqual(err_body["error"], "cannot_read_input")
                    self.assertNotIn(str(tmp_path), out.decode("ascii"))

    def test_default_env_also_ascii_safe(self):
        env = os.environ.copy()
        env.pop("PYTHONIOENCODING", None)
        env.pop("PYTHONUTF8", None)
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(Path(tmp), "d.json", _control(record_id="合成-默认管道"))
            code, out, err = _run(path, env=env)
            self.assertEqual(err, b"")
            self.assertTrue(out.isascii())
            body = json.loads(out.decode("ascii"))
            self.assertTrue(body["ok"])
            self.assertIn(code, {0, 3})


if __name__ == "__main__":
    unittest.main()
