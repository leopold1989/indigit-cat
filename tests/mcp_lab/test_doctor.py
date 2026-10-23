import json
import unittest

from support import workspace
from tools.mcp_lab.doctor import codex_cli_probe, job_object_probe, packages, sqlite_probe, sdk_probe
from tools.mcp_lab.errors import LabError
from dependencies import CODEX_CLI, requires


class DoctorTests(unittest.TestCase):
    def test_reject_wrong_package_version(self):
        root = workspace(self)
        from tools.mcp_lab.doctor import ROOT
        manifest = json.loads((ROOT / "tools/mcp_lab/runtime-packages.json").read_bytes())
        manifest["packages"][0]["version"] = "0.0.0"
        path = root / "wrong-version.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(LabError) as caught:
            packages(path)
        self.assertEqual(caught.exception.code, "dependency_missing")

    def test_reject_wrong_lock_hash(self):
        root = workspace(self)
        from tools.mcp_lab.doctor import ROOT
        manifest = json.loads((ROOT / "tools/mcp_lab/runtime-packages.json").read_bytes())
        manifest["lockSha256"] = "0" * 64
        path = root / "wrong-lock.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(LabError) as caught:
            packages(path)
        self.assertEqual(caught.exception.code, "dependency_missing")

    def test_sqlite_checks_and_cleanup(self):
        result = sqlite_probe()
        self.assertTrue(result["temporaryDirectoryRemoved"])
        self.assertEqual(result["pragmas"]["integrity_check"], "ok")

    def test_real_job_object_tree_and_cleanup(self):
        result = job_object_probe()
        self.assertGreaterEqual(len(result["ownedPids"]), 2)
        self.assertEqual(result["logicalPythonCommands"], 2)
        self.assertEqual(result["activeAfterCleanup"], 0)
        self.assertEqual({item["pid"] for item in result["identities"]}, set(result["ownedPids"]))
        self.assertTrue(all(item["creationFileTime"] > 0 and item["exitConfirmed"] and len(item["executableHash"]) == 64
                            for item in result["identities"]))

    @requires(CODEX_CLI)
    def test_reject_wrong_cli_version(self):
        root = workspace(self)
        from tools.mcp_lab.doctor import ROOT
        identity = json.loads((ROOT / "tools/mcp_lab/codex-cli.json").read_bytes())
        identity["versionOutput"] = "codex-cli wrong-version"
        path = root / "wrong-cli.json"
        path.write_text(json.dumps(identity), encoding="utf-8")
        with self.assertRaises(LabError):
            codex_cli_probe(path)

    def test_reject_host_origin_while_modern_sdk_connects(self):
        import anyio
        result = anyio.run(sdk_probe)
        self.assertEqual(result["protocol"], "2026-07-28")
        self.assertEqual(result["hostRejection"], 421)
        self.assertEqual(result["originRejection"], 403)


if __name__ == "__main__":
    unittest.main()
