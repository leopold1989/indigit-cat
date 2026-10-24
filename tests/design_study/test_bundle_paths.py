import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.design_study.test_bundle_support import BundleFixture
from tools.design_study.errors import StudyError


class BundlePathTests(BundleFixture):
    def test_descendant_reparse_is_rejected_even_with_rights(self) -> None:
        path = self.csv()
        original = Path.lstat
        def tagged(target):
            info = original(target)
            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400) if target == path else info
        with patch.object(Path, "lstat", tagged), self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(os.name == "nt", "Windows junction ancestor characterization")
    def test_real_junction_ancestor_cannot_disappear_through_resolve(self) -> None:
        alias = self.root / "alias"
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(alias), str(self.root)],
                                capture_output=True, timeout=10, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        from tools.design_study.bundle import create_bundle
        with self.assertRaises(StudyError):
            create_bundle(alias / self.study.name, self.output, self.rights)
        self.assertFalse(self.output.exists())
        with self.assertRaises(StudyError):
            create_bundle(self.study, alias / "target", self.rights)
        self.assertFalse((self.root / "target").exists())

    def test_copy_failure_cleans_only_new_owned_destination(self) -> None:
        from tools.design_study import bundle
        before = self.tree(self.study)
        with patch.object(bundle, "copy_artifact", side_effect=OSError("injected copy failure")), self.assertRaises(OSError):
            self.create()
        self.assertFalse(self.output.exists())
        self.assertEqual(self.tree(self.study), before)

    def test_source_mutation_during_copy_does_not_publish_success(self) -> None:
        from tools.design_study import bundle
        original = bundle.copy_artifact
        changed = False
        def mutate(source, destination, artifact):
            nonlocal changed
            original(source, destination, artifact)
            if not changed:
                changed = True
                self.csv().write_bytes(self.csv().read_bytes() + b"\n")
        with patch.object(bundle, "copy_artifact", side_effect=mutate), self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())
