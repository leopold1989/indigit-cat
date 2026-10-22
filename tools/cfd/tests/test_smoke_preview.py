"""Packaging security tests; synthetic JSON is assumed, not measured evidence."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "smoke_preview.py"
SPEC = importlib.util.spec_from_file_location("smoke_preview", SCRIPT)
preview = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preview)


class SmokePreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.flow = self.root / "flow.json"
        self.output = self.root / "viewer.html"

    def test_script_closing_text_remains_inert_json(self):
        hostile = '</script><script>globalThis.pwned=1</script>&<>'
        self.flow.write_text(json.dumps({"assumed_test": hostile}), encoding="utf-8")
        self.assertEqual(preview.bundle(self.flow, self.output), self.output)
        html = self.output.read_text(encoding="utf-8")
        start = '<script id="flow-data" type="application/json">'
        data = html.split(start)[1].split('</script>')[0]
        self.assertNotIn('<', data)
        self.assertNotIn('>', data)
        self.assertNotIn('&', data)
        self.assertEqual(json.loads(data)["assumed_test"], hostile)
        self.assertNotIn('src="smoke_', html)

    def test_existing_output_is_never_modified(self):
        self.flow.write_text('{}', encoding="utf-8")
        self.output.write_text('keep', encoding="utf-8")
        with self.assertRaises(FileExistsError):
            preview.bundle(self.flow, self.output)
        self.assertEqual(self.output.read_text(), 'keep')

    def test_oversized_or_invalid_json_never_creates_output(self):
        for raw in [b'{', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e400}',
                    b' ' * (12 * 1024 * 1024 + 1)]:
            with self.subTest(size=len(raw)):
                self.flow.write_bytes(raw)
                with self.assertRaises(ValueError):
                    preview.bundle(self.flow, self.output)
                self.assertFalse(self.output.exists())

    def test_failed_write_removes_only_the_new_partial_output(self):
        self.flow.write_text('{}', encoding="utf-8")
        real_open = Path.open
        output = self.output

        class FailingWriter:
            def __enter__(self):
                self.stream = real_open(output, 'x', encoding='utf-8')
                return self

            def write(self, text):
                self.stream.write(text[:100])
                raise OSError('assumed disk full')

            def __exit__(self, *args):
                self.stream.close()

        def failing_open(target, mode='r', *args, **kwargs):
            if target == output and mode == 'x':
                return FailingWriter()
            return real_open(target, mode, *args, **kwargs)

        with patch.object(Path, 'open', failing_open):
            with self.assertRaisesRegex(OSError, 'disk full'):
                preview.bundle(self.flow, self.output)
        self.assertFalse(self.output.exists())

    def test_duplicate_template_slot_is_rejected_before_output_creation(self):
        self.flow.write_text('{}', encoding="utf-8")
        template = Path(preview.RESOURCE_DIR, 'smoke_viewer.html').read_text(encoding='utf-8')
        (self.root / 'smoke_viewer.html').write_text(template + '<!-- FLOW_DATA -->', encoding='utf-8')
        for name in ['smoke_flow.js', 'smoke_viewer.js']:
            (self.root / name).write_text('', encoding='utf-8')
        with patch.object(preview, 'RESOURCE_DIR', self.root):
            with self.assertRaisesRegex(ValueError, 'exactly one'):
                preview.bundle(self.flow, self.output)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
