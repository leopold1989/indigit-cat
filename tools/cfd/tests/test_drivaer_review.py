"""Admission failures must not publish an apparently ready measured review."""

from pathlib import Path
from contextlib import ExitStack
import hashlib
import tempfile
import unittest
from unittest.mock import patch

from tools.cfd.drivaer_review import build_review
from tools.cfd.dataset_extract import ExtractionError


class DrivaerReviewTests(unittest.TestCase):
    def assumed_adapters(self, stack):
        # Isolate publication I/O; identity rejection uses the real adapter below.
        columns = ["PIV Plane", "Drag Force (N)", "Lift Force (N)", "Side Force (N)",
                   "Pitching Moment (Nm)", "Yawing Moment (Nm)", "Rolling Moment (Nm)"]
        values = dict.fromkeys(columns, 1.0)
        values["PIV Plane"] = "<assumed>"
        package = {"input_hashes": {"coefficients": "0" * 64},
                   "observations": [{"values": values} for _ in range(8)]}
        stack.enter_context(patch("tools.cfd.drivaer_review.dataset_extract.extract", return_value=package))
        stack.enter_context(patch("tools.cfd.drivaer_review.mean_flow.extract", return_value=Path("assumed-flow.json")))
        stack.enter_context(patch("tools.cfd.drivaer_review.smoke_preview.bundle"))

    def test_publication_binds_marker_to_index_and_escapes_source_text(self):
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            self.assumed_adapters(stack)
            output = Path(temp) / "review"
            index = build_review(Path(temp), output)
            page = index.read_text(encoding="utf-8")
            self.assertEqual(page.count("<tr><th scope='row'>"), 24)
            self.assertIn("&lt;assumed&gt;", page)
            self.assertNotIn("<assumed>", page)
            self.assertEqual((output / "COMPLETE").read_text().strip(), hashlib.sha256(index.read_bytes()).hexdigest())
            self.assertFalse((output / "COMPLETE.tmp").exists())

    def test_partial_marker_write_never_publishes_ready_marker(self):
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            self.assumed_adapters(stack)
            original_open = Path.open

            def fail_marker(path, *args, **kwargs):
                if path.name == "COMPLETE.tmp" and path.parent.name == "review" and args and args[0] == "xb":
                    with original_open(path, "wb") as stream:
                        stream.write(b"partial")
                    raise OSError("injected marker write failure")
                return original_open(path, *args, **kwargs)

            stack.enter_context(patch.object(Path, "open", new=fail_marker))
            output = Path(temp) / "review"
            with self.assertRaisesRegex(OSError, "injected marker write failure"):
                build_review(Path(temp), output)
            self.assertFalse((output / "COMPLETE").exists())
            self.assertEqual((output / "COMPLETE.tmp").read_bytes(), b"partial")

    def test_existing_review_preserves_user_files(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "existing"
            output.mkdir()
            sentinel = output / "index.html"
            sentinel.write_text("existing user report", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                build_review(Path(temp) / "absent-input", output)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "existing user report")
            self.assertEqual(list(output.iterdir()), [sentinel])

    def test_missing_source_has_no_ready_index(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "failed"
            with self.assertRaises(FileNotFoundError):
                build_review(Path(temp), output)
            self.assertFalse((output / "COMPLETE").exists())
            self.assertFalse((output / "index.html").exists())

    def test_unregistered_force_bytes_cannot_become_measured_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "ESTATEBACK_Force.csv").write_text("unregistered assumed fixture", encoding="utf-8")
            output = root / "failed"
            with self.assertRaisesRegex(ExtractionError, "coefficients_sha256 does not match consumed bytes"):
                build_review(root, output)
            self.assertFalse((output / "COMPLETE").exists())
            self.assertFalse((output / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
