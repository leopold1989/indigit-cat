import hashlib
import json

from tests.design_study.test_bundle_support import BundleFixture


class BundleCliTests(BundleFixture):
    def test_bundle_creates_authorized_tree_and_returns_verified_identity(self) -> None:
        before = self.tree(self.study)
        status, stdout, stderr = self.invoke(["bundle", "--study", str(self.study), "--output", str(self.output),
                                              "--rights", str(self.rights)])
        self.assertEqual((status, stderr), (0, ""))
        receipt = json.loads(stdout)
        self.assertEqual(receipt["status"], "verified")
        self.assertEqual(receipt["scientific_validation"], "unvalidated")
        self.assertEqual(receipt["file_count"], len(self.tree(self.output)))
        self.assertEqual(receipt["bundle_manifest_sha256"], hashlib.sha256((self.output / "bundle.json").read_bytes()).hexdigest())
        self.assertEqual(self.tree(self.study), before)
        self.assertEqual((self.output / "bundle-rights.json").read_bytes(), self.rights.read_bytes())

    def test_existing_destination_cli_preserves_user_bytes(self) -> None:
        self.output.mkdir()
        (self.output / "user.txt").write_bytes(b"keep")
        status, stdout, stderr = self.invoke(["bundle", "--study", str(self.study), "--output", str(self.output),
                                              "--rights", str(self.rights)])
        self.assertEqual((status, stdout), (1, ""))
        self.assertEqual((self.output / "user.txt").read_bytes(), b"keep")
        self.assertEqual(json.loads(stderr)["error"]["code"], "output_io")
