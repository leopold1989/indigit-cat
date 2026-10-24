import json

from tests.design_study.test_bundle_support import BundleFixture
from tools.design_study.errors import StudyError


class BundleRightsTests(BundleFixture):
    def test_absent_denied_unbound_and_unknown_rights_reject_before_creation(self) -> None:
        original = json.loads(self.rights.read_text())
        for defect in ("missing", "denied", "hash", "size", "duplicate", "unknown", "source_kind", "identity", "metadata"):
            with self.subTest(defect=defect):
                raw = json.loads(json.dumps(original))
                if defect == "missing":
                    raw["artifacts"].pop()
                elif defect == "denied":
                    raw["artifacts"][0]["redistribution"] = "denied"
                elif defect == "hash":
                    raw["artifacts"][0]["sha256"] = "0" * 64
                elif defect == "size":
                    raw["artifacts"][0]["size_bytes"] += 1
                elif defect == "duplicate":
                    raw["artifacts"].append(raw["artifacts"][0])
                elif defect == "unknown":
                    raw["artifacts"][0]["extra"] = True
                elif defect == "source_kind":
                    raw["artifacts"][0]["basis"] = "official_spec"
                elif defect == "identity":
                    raw["study_identity"] = "0" * 64
                else:
                    raw["metadata_rights"]["redistribution"] = "denied"
                self.rights.write_text(json.dumps(raw), encoding="utf-8")
                before = self.tree(self.study)
                with self.assertRaises(StudyError):
                    self.create()
                self.assertFalse(self.output.exists())
                self.assertEqual(self.tree(self.study), before)

    def test_rights_cannot_authorize_unknown_external_or_executable_files(self) -> None:
        for name in ("Mean Results.csv", "vehicle_cli.exe", "manufacturer.cad", ".env", "user-private.txt"):
            with self.subTest(name=name):
                path = self.study / name
                path.write_bytes(b"not authorized by the format allowlist")
                self.write_rights()
                with self.assertRaises(StudyError):
                    self.create()
                self.assertFalse(self.output.exists())
                path.unlink()

    def test_rights_paths_reject_absolute_traversal_and_case_aliases(self) -> None:
        original = json.loads(self.rights.read_text())
        for path in ("../private.csv", "C:/private.csv", "/private.csv", "cases\\private.csv", "cases//private.csv"):
            raw = json.loads(json.dumps(original))
            raw["artifacts"][0]["path"] = path
            self.rights.write_text(json.dumps(raw), encoding="utf-8")
            with self.subTest(path=path), self.assertRaises(StudyError):
                self.create()
            self.assertFalse(self.output.exists())
