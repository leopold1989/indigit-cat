"""Standard-library checks for the manual GPU verification preparation."""

import importlib.util
import math
from pathlib import Path
import sys
import tempfile
import unittest


class GpuVerifierPreparationTests(unittest.TestCase):
    def setUp(self) -> None:
        path = Path(__file__).with_name("gpu_verify.py")
        self.assertTrue(path.is_file(), "GPU verifier has not been implemented")
        spec = importlib.util.spec_from_file_location("spec002_gpu_verify", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        self.verifier = module

    def test_quadrature_splits_positive_and_negative_work(self) -> None:
        nodes = self.verifier.interval_nodes(4.0, 0.0, 4.0, 4.0, 0.0, 1.0)
        contributions = [(node.constant_force + node.speed**2) * node.speed * node.weight_s for node in nodes]
        self.assertAlmostEqual(math.fsum(max(work, 0.0) for work in contributions), 36.0, places=12)
        self.assertAlmostEqual(math.fsum(min(work, 0.0) for work in contributions), -4.0, places=12)

    def test_constant_speed_and_zero_drag(self) -> None:
        nodes = self.verifier.interval_nodes(30.0, 30.0, 10.0, 1500.0, 176.5197, 0.42)
        total = math.fsum((node.constant_force + 0.42 * node.speed**2) * node.speed * node.weight_s for node in nodes)
        self.assertAlmostEqual(total, 166355.91, places=7)
        nodes = self.verifier.interval_nodes(10.0, 0.0, 2.0, 2.0, 0.0, 0.0)
        total = math.fsum(node.constant_force * node.speed * node.weight_s for node in nodes)
        self.assertAlmostEqual(total, -100.0, places=12)

    def test_reject_nonfinite_result(self) -> None:
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value), self.assertRaises(self.verifier.VerificationFailure):
                self.verifier.compare("bad", [1.0], [value])

    def test_comparison_fails_real_error_and_shape_mismatch(self) -> None:
        self.assertFalse(self.verifier.compare("wrong", [100.0], [101.0]).passed)
        self.assertTrue(self.verifier.compare("near_zero", [0.0], [1e-12]).passed)
        with self.assertRaises(self.verifier.VerificationFailure):
            self.verifier.compare("missing", [1.0, 2.0], [1.0])

    def test_checksum_rejects_changed_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.txt"
            path.write_bytes(b"abc")
            self.verifier.require_hash(path, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
            path.write_bytes(b"changed")
            with self.assertRaises(self.verifier.VerificationFailure):
                self.verifier.require_hash(path, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


if __name__ == "__main__":
    unittest.main()
