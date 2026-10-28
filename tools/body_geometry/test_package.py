"""Independent geometric oracles and byte/identity rejection regressions."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess

from tools.body_geometry import package as p


class SurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (p.ROOT / 'build/body-refinement-req042').mkdir(parents=True, exist_ok=True)

    def test_stale_executable_refused_before_output_creation(self):
        with tempfile.TemporaryDirectory(dir=p.ROOT/'build/body-refinement-req042') as directory:
            root = Path(directory)
            executable = root/'fixture.exe'
            executable.write_bytes(b'fixture; never executed')
            receipt = subprocess.CompletedProcess([], 0, stdout=b'{"sourceFingerprint":"old"}')
            with patch.object(p.subprocess, 'run', return_value=receipt):
                with self.assertRaisesRegex(ValueError, 'executable stale'):
                    p.export(executable, 'fastback', root/'must-not-exist')
            self.assertFalse((root/'must-not-exist').exists())

    def test_tetrahedron_closed_area_and_mutations(self):
        vertices = [(0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)]
        faces = [('body', t) for t in ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))]
        report = p.inspect(vertices, faces)
        self.assertEqual(report['boundaryEdges'], 0)
        self.assertEqual(report['nonmanifoldEdges'], 0)
        self.assertEqual(report['sameDirectionSharedEdges'], 0)
        self.assertAlmostEqual(report['surfaceArea_m2'], (3 + 3**.5)/2)
        self.assertEqual(report['extent_m'], [1., 1., 1.])
        self.assertEqual(p.inspect(vertices, faces[:-1])['boundaryEdges'], 3)
        flipped = faces[:-1] + [('body', (3, 2, 1))]
        self.assertEqual(p.inspect(vertices, flipped)['sameDirectionSharedEdges'], 3)
        self.assertEqual(p.inspect(vertices, faces + [faces[0]])['nonmanifoldEdges'], 3)
        self.assertEqual(p.inspect(vertices, faces + [('body', (0, 0, 1))])['degenerateTriangles'], 1)

    def test_obj_bad_scale_and_indices(self):
        with tempfile.TemporaryDirectory(dir=p.ROOT/'build/body-refinement-req042') as directory:
            file = Path(directory)/'bad.obj'
            for text in ('g a\nv nan 0 0\n', 'g a\nv 0 0 0\nf 1 2 3\n', ''):
                file.write_text(text)
                with self.assertRaises(ValueError):
                    p.read_obj(file)

    def test_binding_rejects_legacy_wrong_id_stale_and_tamper(self):
        with tempfile.TemporaryDirectory(dir=p.ROOT/'build/body-refinement-req042') as directory:
            root = Path(directory)
            config = {'sourceHashes': {name: p.sha(p.ROOT/name) for name in p.SOURCES}}
            p.write_json(root/'configuration.json', config)
            for name in ('surface.obj', 'display.obj', 'quality.json'):
                (root/name).write_text('fixture bytes')
            manifest = {'files': {name: p.sha(root/name) for name in ('surface.obj', 'display.obj', 'configuration.json', 'quality.json')},
                        'geometryId': p.sha(root/'surface.obj'), 'displayId': p.sha(root/'display.obj'), 'configId': p.sha(root/'configuration.json')}
            p.write_json(root/'manifest.json', manifest)
            data = root/'data.json'
            for value, expected in (([], 'JSON object'), ('x' * (p.MAX_DOCUMENT + 1), 'size limit'),
                                    ({'schema': 'mean-flow-2d-1'}, 'unbound aero schema'),
                                    ({'schema': 'cfd-sixwrench-evidence-1', 'geometryId': '0'*64}, 'geometryId'),
                                    ({'schema': 'aeromap-component-cell-2', 'geometryId': manifest['geometryId'], 'configId': '0'*64}, 'configId')):
                p.write_json(data, value)
                with self.assertRaisesRegex(ValueError, expected):
                    p.check_binding(root, data)
            # Fully structured SYNTHETIC evidence, with actual fixture bytes bound.
            example = json.loads((p.ROOT/'docs/design/cfd-contract-examples/valid-fixed-node.json').read_text(encoding='utf-8'))
            record = example['nodes'][0]['evidence']
            for key, name in (('geometry', 'surface.obj'), ('config', 'configuration.json')):
                raw = (root/name).read_bytes()
                record[key+'Id'] = p.sha(root/name)
                artifact = next(a for a in record['artifacts'] if a['id'] == key)
                artifact.update(path=None, inlineUtf8=raw.decode('utf-8'), bytes=len(raw), sha256=p.sha(root/name))
            p.write_json(data, record)
            self.assertEqual(p.check_binding(root, data)['identity'], 'match')
            self.assertFalse(p.check_binding(root, data)['mapEligible'])
            # Correct identity cannot bypass the existing full CFD schema validator.
            p.write_json(data, dict(schema='cfd-sixwrench-evidence-1', geometryId=manifest['geometryId'], configId=manifest['configId']))
            from tools.cfd.contracts import ContractError
            with self.assertRaises(ContractError):
                p.check_binding(root, data)
            changed = copy.deepcopy(manifest)
            changed['geometryId'] = '0'*64
            p.write_json(root/'manifest.json', changed)
            with self.assertRaisesRegex(ValueError, 'identity hash mismatch'):
                p.check_binding(root, data)
            p.write_json(root/'manifest.json', manifest)
            (root/'surface.obj').write_text('tampered')
            with self.assertRaisesRegex(ValueError, 'artifact hash mismatch'):
                p.check_binding(root, data)
            (root/'surface.obj').write_text('fixture bytes')
            config['sourceHashes'][p.SOURCES[0]] = '0'*64
            p.write_json(root/'configuration.json', config)
            manifest['files']['configuration.json'] = p.sha(root/'configuration.json')
            manifest['configId'] = p.sha(root/'configuration.json')
            p.write_json(root/'manifest.json', manifest)
            with self.assertRaisesRegex(ValueError, 'package stale'):
                p.check_binding(root, data)


if __name__ == '__main__':
    unittest.main()
