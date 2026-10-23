import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dependencies
from tools.mcp_lab.errors import LabError


class DependencyGateTests(unittest.TestCase):
    def test_missing_regular_file_skips_with_not_run_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / 'absent' / 'vehicle_cli.exe'
            with patch.object(dependencies, '_vehicle_cli_path', return_value=missing):
                with self.assertRaises(unittest.SkipTest) as caught:
                    dependencies.require(self, dependencies.VEHICLE_CLI)
        self.assertIn('NOT-RUN', str(caught.exception))

    def test_existing_directory_is_explicit_failure_not_skip(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(dependencies, '_vehicle_cli_path', return_value=Path(directory)):
                with self.assertRaises(AssertionError):
                    dependencies.require(self, dependencies.VEHICLE_CLI)

    def test_present_regular_file_proceeds_without_skip_or_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / 'vehicle_cli.exe'
            exe.write_bytes(b'x')
            with patch.object(dependencies, '_vehicle_cli_path', return_value=exe):
                dependencies.require(self, dependencies.VEHICLE_CLI)

    def test_requires_propagates_real_function_error_after_present_gate(self):
        @dependencies.requires(dependencies.VEHICLE_CLI)
        def run(testcase):
            raise LabError('identity_mismatch', 'fixed binary hash changed')
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / 'vehicle_cli.exe'
            exe.write_bytes(b'x')
            with patch.object(dependencies, '_vehicle_cli_path', return_value=exe):
                with self.assertRaises(LabError) as caught:
                    run(self)
        self.assertEqual(caught.exception.code, 'identity_mismatch')

    def test_missing_localappdata_skips_not_keyerror(self):
        with patch.dict(os.environ):
            os.environ.pop('LOCALAPPDATA', None)
            with self.assertRaises(unittest.SkipTest) as caught:
                dependencies.require(self, dependencies.CODEX_CLI)
        self.assertIn('LOCALAPPDATA', str(caught.exception))

    def test_archive_missing_skips_with_reason(self):
        with self.assertRaises(unittest.SkipTest) as caught:
            dependencies.require_archive(self, 'experiments/mcp-lab/definitely-absent.sse')
        self.assertIn('NOT-RUN', str(caught.exception))

    def test_archive_existing_directory_fails_not_skip(self):
        with self.assertRaises(AssertionError):
            dependencies.require_archive(self, 'tools')


if __name__ == '__main__':
    unittest.main()
