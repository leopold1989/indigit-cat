"""Task16 registration/admission rejection tests; fixtures are not native evidence."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import three_qa as qa
from tools import three_qa_scene as scene


class SceneAdmissionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        source = self.root / 'src/part.cpp'
        source.parent.mkdir()
        source.write_bytes(b'current native input')
        self.source = {'path': 'src/part.cpp', **{k: v for k, v in qa.identity(source).items() if k != 'path'}}
        self.recipe = {'sources': {}, 'binaries': {
            'vehicle_geometry_export': {'sha256': '1' * 64},
            'vehicle_studio_display_export': {'sha256': '2' * 64},
            'vehicle_desktop': {'sha256': '3' * 64}}}
        qa.write_json(self.root / 'recipe.json', self.recipe)
        self.geometry = {'schema': 'workbench-native-geometry-admission-1', 'trust': {'native': 'body'},
            'producer': {'buildScope': 'NATIVE', 'executableSha256': '1' * 64}}
        self.display = {'schema': 'workbench-native-display-admission-1', 'body': self.geometry['trust'],
            'producer': {'buildScope': 'NATIVE', 'executableSha256': '2' * 64, 'qtExecutableSha256': '3' * 64},
            'sourceFiles': [self.source]}
        self.config = {}
        self.context = {'native': {'receipt': qa.identity(self.root / 'recipe.json')}, 'task16': {}}
        self.pin()
        native = patch.object(qa, 'require_native_sources')
        self.native = native.start()
        self.addCleanup(native.stop)

    def pin(self):
        for kind, data in (('GEOMETRY', self.geometry), ('DISPLAY', self.display)):
            file = self.root / (kind + '.json')
            qa.write_json(file, data)
            binding = qa.identity(file)
            self.config['WORKBENCH_' + kind + '_ADMISSION'] = str(file)
            self.config['WORKBENCH_' + kind + '_ADMISSION_SHA256'] = binding['sha256']
        qa.write_json(self.root / 'launch.json', self.config)
        self.context['task16']['launchConfig'] = qa.identity(self.root / 'launch.json')

    def admit(self):
        return scene.publication(self.root, self.context)

    def test_explicit_current_publication_and_native_source_check(self):
        self.assertEqual(self.admit(), self.config)
        self.native.assert_called_once_with(self.root, self.recipe['sources'])

    def test_missing_settings_has_no_historical_fallback(self):
        self.context.pop('task16')
        self.assertRaisesRegex(qa.QaError, 'explicit current', self.admit)

    def test_reject_stale_launch_bytes(self):
        (self.root / 'launch.json').write_bytes(b'{}')
        self.assertRaises(qa.QaError, self.admit)

    def test_reject_stale_descriptor_bytes(self):
        (self.root / 'DISPLAY.json').write_bytes(b'{}')
        self.assertRaisesRegex(qa.QaError, 'pin mismatch', self.admit)

    def test_reject_other_body_even_when_descriptor_hash_is_valid(self):
        self.display['body'] = {'native': 'other'}
        self.pin()
        self.assertRaisesRegex(qa.QaError, 'same-body', self.admit)

    def test_reject_other_exporter_even_when_descriptor_hash_is_valid(self):
        self.display['producer']['executableSha256'] = 'f' * 64
        self.pin()
        self.assertRaisesRegex(qa.QaError, 'producer differs', self.admit)

    def test_reject_other_qt_binary(self):
        self.display['producer']['qtExecutableSha256'] = 'f' * 64
        self.pin()
        self.assertRaisesRegex(qa.QaError, 'another native binary', self.admit)

    def test_reject_relabelled_publication_source(self):
        (self.root / self.source['path']).write_bytes(b'changed source')
        self.assertRaises(qa.QaError, self.admit)

    def test_reject_missing_source_inventory(self):
        self.display['sourceFiles'] = []
        self.pin()
        self.assertRaisesRegex(qa.QaError, 'source files', self.admit)

    def test_reject_config_that_can_start_a_physical_service(self):
        self.config['WORKBENCH_SERVICE_SESSION'] = 'not-allowed'
        self.pin()
        self.assertRaisesRegex(qa.QaError, 'only selects', self.admit)

    def test_reject_relative_descriptor(self):
        self.config['WORKBENCH_DISPLAY_ADMISSION'] = 'DISPLAY.json'
        qa.write_json(self.root / 'launch.json', self.config)
        self.context['task16']['launchConfig'] = qa.identity(self.root / 'launch.json')
        self.assertRaisesRegex(qa.QaError, 'absolute', self.admit)

    def test_registers_both_actual_browser_http_cases_without_enabling_task17(self):
        rows = [r for r in qa.registry() if r['task'] == 16]
        self.assertEqual([r['case'] for r in rows], ['happy', 'failure'])
        self.assertTrue(all(r['status'] == 'IMPLEMENTED' and 'browser' in r['surfaces'] and 'http' in r['surfaces'] for r in rows))
        self.assertEqual(qa.availability(17), ('NOT_IMPLEMENTED', 3))


if __name__ == '__main__':
    unittest.main()
