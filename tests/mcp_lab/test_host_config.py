import tomllib
import unittest

from support import prepared
from tools.mcp_lab.errors import LabError


class HostConfigTests(unittest.TestCase):
    def test_api_failure_after_open_releases_real_exclusive_file_lock(self):
        from unittest.mock import patch
        import win32api
        import win32con
        import win32file
        from tools.mcp_lab.host_file import LockedConfig
        root, _, _ = prepared(self)
        path = root / 'existing.toml'
        raw = b'model="keep"\n'
        path.write_bytes(raw)
        target = LockedConfig(path)
        failure = win32api.error(5, 'GetFileInformationByHandle', 'injected API failure')
        self.assertFalse(isinstance(failure, OSError))
        with patch('tools.mcp_lab.host_file.win32file.GetFileInformationByHandle', side_effect=failure):
            with self.assertRaises(win32api.error):
                target.__enter__()
        self.assertIsNone(target.handle)
        exclusive = win32file.CreateFile(str(path), win32con.GENERIC_READ | win32con.GENERIC_WRITE,
            0, None, win32con.OPEN_EXISTING, 0, None)
        exclusive.Close()
        self.assertEqual(path.read_bytes(), raw)

    def test_namespace_merge_and_exact_restore_keep_other_configuration_bytes(self):
        root, store, campaign = prepared(self)
        project = root / 'project'
        (project / '.codex').mkdir(parents=True)
        path = project / '.codex/config.toml'
        original = b'# keep byte spacing\r\nmodel = "original-model"\r\n[mcp_servers.other]\r\nurl = "http://127.0.0.1:1/other"\r\n'
        path.write_bytes(original)
        from tools.mcp_lab.host_config import configure, restore
        result = configure(store, campaign, project=project)
        self.assertTrue(path.read_bytes().startswith(original))
        table = tomllib.loads(path.read_text())['mcp_servers']['vehicle_lab_req029']
        self.assertEqual(table['bearer_token_env_var'], 'VEHICLE_LAB_MCP_TOKEN')
        self.assertEqual(len(table['enabled_tools']), 7)
        self.assertNotIn('bearer_token', table)
        self.assertEqual(configure(store, campaign, project=project)['receiptId'], result['receiptId'])
        restore(store, campaign, project=project)
        self.assertEqual(path.read_bytes(), original)

    def test_restore_refuses_concurrent_changes_without_overwriting_them(self):
        root, store, campaign = prepared(self)
        project = root / 'project'
        project.mkdir()
        from tools.mcp_lab.host_config import configure, restore
        configure(store, campaign, project=project)
        path = project / '.codex/config.toml'
        changed = path.read_bytes() + b'\n# user concurrent edit\n'
        path.write_bytes(changed)
        with self.assertRaises(LabError) as caught:
            restore(store, campaign, project=project)
        self.assertEqual(caught.exception.code, 'idempotency_conflict')
        self.assertEqual(path.read_bytes(), changed)
        path.unlink()
        with self.assertRaises(LabError):
            configure(store, campaign, project=project)
        self.assertFalse(path.exists())

    def test_original_absence_is_restored_and_existing_lab_namespace_is_backed_up(self):
        root, store, campaign = prepared(self)
        project = root / 'project'
        project.mkdir()
        from tools.mcp_lab.host_config import configure, restore
        configure(store, campaign, project=project)
        path = project / '.codex/config.toml'
        restore(store, campaign, project=project)
        self.assertFalse(path.exists())
        raw = b'[mcp_servers.vehicle_lab_req029]\nurl="http://127.0.0.1:2/old"\n[mcp_servers.other]\nurl="http://127.0.0.1:3/keep"\n'
        path.write_bytes(raw)
        configure(store, campaign, project=project)
        restore(store, campaign, project=project)
        self.assertEqual(path.read_bytes(), raw)

    def test_reparse_ancestor_is_refused_before_any_project_write(self):
        root, store, campaign = prepared(self)
        target = root / 'real-project'
        target.mkdir()
        link = root / 'linked-project'
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        self.addCleanup(link.rmdir)
        from tools.mcp_lab.host_config import configure
        with self.assertRaises(LabError):
            configure(store, campaign, project=link)
        self.assertFalse((target / '.codex/config.toml').exists())
