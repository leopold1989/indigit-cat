import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from tools.mcp_lab import prototype_backend, prototype_study
from tools.mcp_lab.errors import LabError


def scenario(config: str = "ice-assumed.json") -> bytes:
    path = prototype_backend.CONFIG_ROOT / config
    return json.dumps({
        "schemaVersion": prototype_backend.SCENARIO_KIND,
        "campaignId": str(uuid4()),
        "caseId": str(uuid4()),
        "seed": 42,
        "purpose": "bounded prototype integration test",
        "prototypeConfig": config,
        "prototypeConfigSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "checks": list(prototype_backend.CHECKS),
    }, separators=(",", ":")).encode()


class PrototypeBackendTests(unittest.TestCase):
    def test_strict_scenario_rejects_traversal_duplicate_and_nonfinite(self):
        parsed = prototype_backend.parse_scenario(scenario())
        self.assertEqual(parsed.config_relative, "ice-assumed.json")
        for name in ("../ice-assumed.json", "/tmp/ice-assumed.json", "tests\\ice-assumed.json"):
            raw = scenario()
            value = json.loads(raw)
            value["prototypeConfig"] = name
            with self.assertRaises(LabError):
                prototype_backend.parse_scenario(json.dumps(value).encode())
        with self.assertRaises(LabError):
            prototype_backend.parse_scenario(b'{"schemaVersion":"prototype-scenario-1","schemaVersion":"x"}')
        raw = scenario().replace(b'"seed":42', b'"seed":NaN')
        with self.assertRaises(LabError):
            prototype_backend.parse_scenario(raw)
        overflow = scenario().replace(b'"seed":42', b'"seed":1e400')
        with self.assertRaises(LabError):
            prototype_backend.parse_scenario(overflow)

    def test_preflight_rejects_cli_without_prototype_capability(self):
        with tempfile.TemporaryDirectory() as directory:
            cli = Path(directory) / "vehicle_cli"
            cli.write_bytes(b"verified fixture")
            digest = hashlib.sha256(cli.read_bytes()).hexdigest()
            receipt = subprocess.CompletedProcess([str(cli), "--help"], 0,
                                                  stdout="legacy only\n", stderr="")
            with patch("tools.mcp_lab.prototype_backend.subprocess.run", return_value=receipt):
                with self.assertRaises(LabError) as caught:
                    prototype_backend.preflight(cli, digest)
            self.assertEqual(caught.exception.code, "version_unsupported")
            with patch("tools.mcp_lab.prototype_backend.subprocess.run",
                       side_effect=subprocess.TimeoutExpired("help", 15)):
                with self.assertRaises(LabError) as timeout:
                    prototype_backend.preflight(cli, digest)
            self.assertEqual(timeout.exception.code, "dependency_missing")

    def test_preflight_rejects_cli_without_prototype_study_capability(self):
        with tempfile.TemporaryDirectory() as directory:
            cli = Path(directory) / "vehicle_cli"
            cli.write_bytes(b"verified fixture")
            digest = hashlib.sha256(cli.read_bytes()).hexdigest()
            base = subprocess.CompletedProcess(
                [str(cli), "--help"],
                0,
                stdout="--model prototype --prototype-config --replay\n",
                stderr="",
            )
            unsupported = subprocess.CompletedProcess(
                [str(cli), "--prototype-study"],
                2,
                stdout="",
                stderr="Unknown option --prototype-study\n",
            )
            with patch(
                "tools.mcp_lab.prototype_study.subprocess.run",
                side_effect=[base, unsupported],
            ):
                with self.assertRaises(LabError) as caught:
                    prototype_study.preflight(cli, digest)
            self.assertEqual(caught.exception.code, "version_unsupported")

    def test_materialize_rejects_symlink_escape(self):
        if os.name == "nt":
            self.skipTest("symlink fixture privilege differs on Windows")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "root"
            root.mkdir()
            outside = Path(directory) / "outside.json"
            outside.write_bytes(scenario())
            (root / "linked.json").symlink_to(outside)
            raw = scenario()
            value = json.loads(raw)
            value["prototypeConfig"] = "linked.json"
            value["prototypeConfigSha256"] = hashlib.sha256(outside.read_bytes()).hexdigest()
            with self.assertRaises(LabError) as caught:
                prototype_backend.materialize(
                    prototype_backend.parse_scenario(json.dumps(value).encode()),
                    Path(directory) / "work", root)
            self.assertEqual(caught.exception.code, "path_forbidden")


class PrototypeBackendNativeTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("VEHICLE_CLI_BINARY"), "VEHICLE_CLI_BINARY not provided")
    def test_real_cli_manifest_hash_and_native_replay(self):
        cli = Path(os.environ["VEHICLE_CLI_BINARY"]).resolve()
        parsed = prototype_backend.parse_scenario(scenario())
        capability = prototype_backend.preflight(
            cli, hashlib.sha256(cli.read_bytes()).hexdigest())
        self.assertTrue(capability["available"])
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "attempt"
            calls = []

            def run(argv, folder, label):
                calls.append({"argv": argv, "label": label, "cwd": str(folder)})
                completed = subprocess.run(argv, cwd=folder, shell=False, check=False,
                                           capture_output=True, text=True, timeout=120)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                return completed.returncode

            summary = prototype_backend.execute(
                parsed, work, cli, hashlib.sha256(cli.read_bytes()).hexdigest(), run)
            self.assertEqual([item["label"] for item in calls], ["solve", "replay"])
            self.assertEqual(summary["scientificAcceptance"], "EXCLUDED")
            self.assertGreater(summary["rows"], 1)
            manifest = work / "trajectory.csv.manifest.json"
            self.assertEqual(summary["manifestSha256"],
                             hashlib.sha256(manifest.read_bytes()).hexdigest())
            (work / "trajectory.csv").write_bytes(b"tampered\n")
            with self.assertRaises(LabError) as caught:
                prototype_backend.validate_output(
                    parsed,
                    prototype_backend.PreparedInput(
                        work / "prototype-config.json",
                        work / "prototype-definition.json",
                        summary["configSha256"], summary["definitionSha256"]),
                    work, 0)
            self.assertEqual(caught.exception.code, "artifact_corrupt")


if __name__ == "__main__":
    unittest.main()
