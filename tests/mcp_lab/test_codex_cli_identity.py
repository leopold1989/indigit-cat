import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.mcp_lab import model_isolation
from tools.mcp_lab.doctor import codex_cli_probe
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import sha256
from dependencies import CODEX_CLI, requires


class CodexCliIdentityTests(unittest.TestCase):
    def _identity(self, **overrides):
        identity = json.loads((Path(model_isolation.__file__).with_name('codex-cli.json')).read_bytes())
        identity.update(overrides)
        return identity

    def _tempdir(self):
        temporary = tempfile.TemporaryDirectory(prefix='codex-cli-identity-')
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def _write_identity(self, **overrides):
        path = self._tempdir() / 'codex-cli.json'
        path.write_text(json.dumps(self._identity(**overrides)), encoding='utf-8')
        return path

    @requires(CODEX_CLI)
    def test_fixed_cli_resolves_registered_exe_and_hash(self):
        path, identity = model_isolation.fixed_cli()
        self.assertTrue(path.is_file())
        self.assertEqual(sha256(path), identity['sha256'])
        self.assertEqual(identity['versionOutput'], 'codex-cli 0.163.0-alpha.11.2')

    def test_missing_exe_rejected_as_dependency_missing(self):
        with patch.dict(os.environ, {'LOCALAPPDATA': str(self._tempdir())}):
            with self.assertRaises(LabError) as caught:
                model_isolation.fixed_cli()
        self.assertEqual(caught.exception.code, 'dependency_missing')
        self.assertIn('missing', caught.exception.message)

    @requires(CODEX_CLI)
    def test_wrong_hash_rejected_by_probe(self):
        with self.assertRaises(LabError) as caught:
            codex_cli_probe(self._write_identity(sha256='0' * 64))
        self.assertEqual(caught.exception.code, 'dependency_missing')
        self.assertIn('hash changed', caught.exception.message)

    @requires(CODEX_CLI)
    def test_wrong_version_rejected_by_probe(self):
        with self.assertRaises(LabError) as caught:
            codex_cli_probe(self._write_identity(versionOutput='codex-cli 0.0.0'))
        self.assertEqual(caught.exception.code, 'dependency_missing')
        self.assertIn('version mismatch', caught.exception.message)

    def test_missing_exe_rejected_by_probe(self):
        identity_path = self._write_identity(localAppDataRelativePath='OpenAI/Codex/bin/does-not-exist/codex.exe')
        with self.assertRaises(LabError) as caught:
            codex_cli_probe(identity_path)
        self.assertEqual(caught.exception.code, 'dependency_missing')
        self.assertIn('missing', caught.exception.message)


if __name__ == '__main__':
    unittest.main()
