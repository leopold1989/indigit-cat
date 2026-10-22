import json
import tempfile
import unittest
from pathlib import Path

from tools.mcp_lab.errors import LabError
from tools.mcp_lab.recording import read_recording


class RecordingIdentityTests(unittest.TestCase):
    fixtures = Path(__file__).resolve().parents[1] / "data/model-identity/c939731"

    def test_genuine_current_baselines_remain_readable(self) -> None:
        for name in ("legacy", "legacy-grade", "extended", "extended-grade", "dynamic"):
            with self.subTest(path=name), tempfile.TemporaryDirectory() as directory:
                path, scenario, _ = self.copy_fixture(name, Path(directory))
                recording = read_recording(path, scenario)
                self.assertEqual(len(recording.rows), 151 if name == "dynamic" else 6)
                self.assertEqual(recording.manifest["scientific_validation"], "unvalidated")

    def test_unknown_version_cannot_pass_using_current_columns(self) -> None:
        for name in ("legacy", "legacy-grade", "extended", "extended-grade", "dynamic"):
            with self.subTest(path=name), tempfile.TemporaryDirectory() as directory:
                path, scenario, manifest = self.copy_fixture(name, Path(directory))
                manifest["model_version"] = "unsupported-old-version"
                self.manifest_path(path).write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaisesRegex(LabError, "UnsupportedModelVersion") as error:
                    read_recording(path, scenario)
                self.assertEqual(error.exception.code, "version_unsupported")

    def test_mixed_contract_cannot_pass_using_current_columns(self) -> None:
        for name in ("legacy", "legacy-grade", "extended", "extended-grade", "dynamic"):
            fields = ("csv_schema", "integrator") + (("backend", "backend_version", "integration_identity") if name == "dynamic" else ())
            for field in fields:
                with self.subTest(path=name, field=field), tempfile.TemporaryDirectory() as directory:
                    path, scenario, manifest = self.copy_fixture(name, Path(directory))
                    manifest[field] = "foreign-contract"
                    self.manifest_path(path).write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaisesRegex(LabError, "MixedIdentityContract: " + field) as error:
                        read_recording(path, scenario)
                    self.assertEqual(error.exception.code, "artifact_corrupt")

    def test_rehashed_csv_preamble_cannot_contradict_manifest(self) -> None:
        import hashlib
        for name in ("legacy", "extended", "dynamic"):
            with self.subTest(path=name), tempfile.TemporaryDirectory() as directory:
                path, scenario, manifest = self.copy_fixture(name, Path(directory))
                original = path.read_bytes()
                # Keep every column and sample intact; only the CSV's own
                # declared identity disagrees, even after a matching hash.
                changed = original.replace(manifest["model_version"].encode(), b"foreign-contract", 1)
                self.assertNotEqual(changed, original)
                path.write_bytes(changed)
                manifest["csv_bytes"] = len(changed)
                manifest["csv_sha256"] = hashlib.sha256(changed).hexdigest()
                self.manifest_path(path).write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaisesRegex(LabError, "MixedIdentityContract"):
                    read_recording(path, scenario)

    @staticmethod
    def manifest_path(path: Path) -> Path:
        return path.with_name(path.name + ".manifest.json")

    def copy_fixture(self, name: str, directory: Path) -> tuple:
        path = directory / (name + ".csv")
        path.write_bytes((self.fixtures / path.name).read_bytes())
        manifest = json.loads((self.fixtures / (path.name + ".manifest.json")).read_bytes())
        if name == "dynamic":
            config = directory / "input.json"
            config.write_bytes((self.fixtures / "dynamic-d1.json").read_bytes())
            manifest["dynamic_config_path"] = str(config)
            manifest["options"] = [["--model", "dynamic"], ["--dynamic-config", str(config)]]
        self.manifest_path(path).write_text(json.dumps(manifest), encoding="utf-8")
        scenario = {"modelMode": name.split("-")[0], "powertrain": "combustion" if name == "dynamic" else "electric",
                    "parameters": {"durationS": {"value": .15 if name == "dynamic" else .005},
                                   "stepS": {"value": .001}, "roadGrade": {"value": .05 if name.endswith("-grade") else 0}}}
        return path, scenario, manifest
