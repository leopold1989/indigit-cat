"""Real CLI admission negatives over supplied native canonical bytes."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from . import package as p


class StudioQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.executable = Path(os.environ['BODY_GEOMETRY_EXPORT']).resolve(strict=True)
        cls.baseline = Path(os.environ['BODY_GEOMETRY_PACKAGE']).resolve(strict=True)
        cls.evidence = Path(os.environ['BODY_GEOMETRY_TEST_EVIDENCE']).resolve()
        cls.evidence.mkdir(parents=True, exist_ok=True)

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)/'package'
        shutil.copytree(self.baseline, self.directory)
        self.artifact = Path(tempfile.mkdtemp(prefix=self.id().rsplit('.', 1)[-1]+'-', dir=self.evidence))

    def invoke(self, *arguments: str) -> subprocess.CompletedProcess[bytes]:
        argv = [sys.executable, '-B', '-s', '-m', 'tools.body_geometry', *arguments]
        with subprocess.Popen(argv, cwd=p.ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            stdout, stderr = child.communicate(timeout=180)
            result = subprocess.CompletedProcess(argv, child.returncode, stdout, stderr)
            p.write_json(self.artifact/'command.json', {'argv': argv, 'cwd': str(p.ROOT), 'pid': child.pid,
                         'exitCode': result.returncode, 'ownedProcessExited': child.poll() is not None})
        (self.artifact/'stdout.json').write_bytes(result.stdout)
        (self.artifact/'stderr.txt').write_bytes(result.stderr)
        return result

    def quality(self):
        result = self.invoke('quality', '--executable', str(self.executable), '--package', str(self.directory))
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report['solverReady'])
        self.assertFalse(report['mapEligible'])
        return report

    def retain(self, name: str, raw: bytes) -> None:
        (self.directory/name).write_bytes(raw)
        (self.artifact/name).write_bytes(raw)
        p.write_json(self.artifact/'mutation.json', {'path': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)})

    def triangles(self, change: str) -> None:
        raw = (self.directory/'triangles.u32le').read_bytes()
        faces = list(struct.iter_unpack('<IIIII', raw[8:]))
        a, b, c, component, patch = faces[0]
        match change:
            case 'crack':
                faces = faces[1:]
            case 'flip':
                faces[0] = (b, a, c, component, patch)
            case 'degenerate':
                faces[0] = (a, a, c, component, patch)
            case unreachable:
                from typing import assert_never
                assert_never(unreachable)
        raw = struct.pack('<Q', len(faces))+b''.join(struct.pack('<IIIII', *f) for f in faces)
        self.retain('triangles.u32le', raw)

    def assert_check(self, report, name: str, status: str) -> None:
        selected = [c for c in report['checks'] if c['name'] == name]
        self.assertTrue(selected)
        self.assertTrue(any(c['status'] == status and c['witness'] for c in selected), selected)

    def test_missing_conditions_keep_closed_surface_unknown(self) -> None:
        # Given native closed geometry; When actual quality CLI runs; Then no solver admission.
        report = self.quality()
        self.assertEqual(report['status'], 'UNKNOWN')
        for name in ('OBJRoundtrip', 'STLRoundtrip', 'STLNormals', 'patchCoverage', 'sourceBinding'):
            self.assert_check(report, name, 'PASS')
        for name in ('fullSteeringSuspension', 'hoodPowerPackaging', 'engine720Cycle', 'solverCondition'):
            self.assert_check(report, name, 'UNKNOWN')

    def test_crack_has_actual_native_topology_failure(self) -> None:
        # Given removed original face 0; When auditing its bytes; Then closure fails.
        self.triangles('crack')
        report = self.quality()
        self.assertEqual(report['status'], 'FAIL')
        self.assert_check(report, 'closedOrientedManifold', 'FAIL')
        self.assertGreater(report['nativeAudit']['audit']['boundaryEdges'], 0)

    def test_flipped_face_has_actual_native_direction_failure(self) -> None:
        # Given reversed face 0; When auditing; Then opposite half-edge incidence fails.
        self.triangles('flip')
        report = self.quality()
        self.assert_check(report, 'closedOrientedManifold', 'FAIL')
        self.assertGreater(report['nativeAudit']['audit']['sameDirectionEdges'], 0)

    def test_degenerate_face_preserves_native_diagnostic(self) -> None:
        # Given face 0 repeats vertex 0; When auditing; Then degeneracy fails.
        self.triangles('degenerate')
        report = self.quality()
        self.assert_check(report, 'degenerateDuplicate', 'FAIL')
        self.assertGreater(report['nativeAudit']['audit']['degenerateFaces'], 0)

    def test_self_intersection_has_bound_native_triangle_witness(self) -> None:
        # Given a paint vertex folded below the floor; When auditing; Then exact intersection witness fails.
        raw = bytearray((self.directory/'vertices.f64le').read_bytes())
        vertices = list(struct.iter_unpack('<ddd', raw[8:]))
        faces = list(struct.iter_unpack('<IIIII', (self.directory/'triangles.u32le').read_bytes()[8:]))
        paint = {v for a, b, c, _, patch in faces if patch == 0 for v in (a, b, c)}
        tip = min(paint, key=lambda i: vertices[i][0]**2+vertices[i][1]**2)
        struct.pack_into('<d', raw, 8+tip*24+16, .1)
        self.retain('vertices.f64le', bytes(raw))
        p.write_json(self.artifact/'vertex-witness.json', {'vertex0': tip, 'before': vertices[tip], 'afterZ_m': .1})
        report = self.quality()
        self.assert_check(report, 'selfAndBoundaryIntersection', 'FAIL')
        self.assertEqual(report['nativeAudit']['verticesSha256'], hashlib.sha256(raw).hexdigest())

    def test_missing_patch_manifest_is_rejected(self) -> None:
        # Given missing floor patch role; When auditing; Then coverage fails.
        doc = json.loads((self.directory/'patch-manifest.json').read_bytes())
        doc['patches'] = [entry for entry in doc['patches'] if entry['id'] != 5]
        self.retain('patch-manifest.json', json.dumps(doc).encode())
        self.assert_check(self.quality(), 'patchCoverage', 'FAIL')

    def test_repacked_decimal_preview_cannot_disagree_with_canonical_buffers(self) -> None:
        # Given repacked but inconsistent decimal coordinates; When auditing; Then derivation fails.
        doc = json.loads((self.directory/'geometry.float64.json').read_bytes())
        doc['verticesFloat64'][0][2] += .001
        self.retain('geometry.float64.json', json.dumps(doc).encode())
        outer = json.loads((self.directory/'export-manifest.json').read_bytes())
        outer['files']['geometry.float64.json'] = {'bytes': (self.directory/'geometry.float64.json').stat().st_size,
                                                   'sha256': p.sha(self.directory/'geometry.float64.json')}
        del outer['exportPackageHash']
        raw = json.dumps(outer, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        outer['exportPackageHash'] = hashlib.sha256(b'studio-engineering-export-1\0'+raw).hexdigest()
        self.retain('export-manifest.json', json.dumps(outer).encode())
        self.assert_check(self.quality(), 'Float64JSONRoundtrip', 'FAIL')

    def test_wrong_units_are_rejected_without_conversion(self) -> None:
        # Given mm claim on native metre bytes; When auditing; Then SI contract fails.
        doc = json.loads((self.directory/'configuration.json').read_bytes())
        doc['positionUnit'] = 'mm'
        self.retain('configuration.json', json.dumps(doc).encode())
        self.assert_check(self.quality(), 'SIUnits', 'FAIL')

    def test_undefined_Q_has_field_witness(self) -> None:
        # Given invalid moment reference; When auditing; Then definition fails.
        doc = json.loads((self.directory/'configuration.json').read_bytes())
        doc['Q_m'] = 'undefined'
        self.retain('configuration.json', json.dumps(doc).encode())
        self.assert_check(self.quality(), 'QDefinition', 'FAIL')

    def test_stale_source_inventory_is_rejected(self) -> None:
        # Given a source hash from another checkout; When auditing; Then source binding fails.
        doc = json.loads((self.directory/'configuration.json').read_bytes())
        doc['sourceHashes']['src/studio_geometry.cpp'] = '0'*64
        self.retain('configuration.json', json.dumps(doc).encode())
        self.assert_check(self.quality(), 'sourceBinding', 'FAIL')

    def test_forged_saved_audit_cannot_hide_crack(self) -> None:
        # Given stale all-PASS audit with altered buffer; When auditing; Then fresh native proof wins.
        self.triangles('crack')
        doc = json.loads((self.directory/'audit.json').read_bytes())
        for check in doc['checks']:
            check['status'] = 'PASS'
        doc['solverReady'] = True
        self.retain('audit.json', json.dumps(doc).encode())
        self.assert_check(self.quality(), 'closedOrientedManifold', 'FAIL')

    def test_truncated_buffer_is_rejected_before_audit(self) -> None:
        # Given fewer than 8 count bytes; When quality CLI parses; Then malformed input is explicit.
        self.retain('triangles.u32le', b'broken')
        result = self.invoke('quality', '--executable', str(self.executable), '--package', str(self.directory))
        self.assertEqual(result.returncode, 2)
        self.assertIn(b'count/byteLength mismatch', result.stderr)

    def test_legacy_neutral_is_not_studio(self) -> None:
        # Given the legacy package schema; When entering studio admission; Then reject producer.
        self.retain('manifest.json', b'{"schema":"authored-body-package-1"}')
        result = self.invoke('quality', '--executable', str(self.executable), '--package', str(self.directory))
        self.assertEqual(result.returncode, 2)
        self.assertIn(b'legacy neutral/foreign producer', result.stderr)

    def test_malformed_assembly_is_rejected_with_field_witness(self) -> None:
        # Given malformed canonical assembly fields; When the real CLI runs; Then diagnose without crashing.
        original = (self.directory/'assembly.canonical.json').read_bytes()
        (self.artifact/'original-assembly.canonical.json').write_bytes(original)
        parts = json.loads(original)['components']
        zero = '0000000000000000'
        translations = (
            ('noniterable', 7), ('null', None), ('string', zero), ('object', {}),
            ('short-vector', [zero, zero]), ('long-vector', [zero]*4),
            ('short-hex', ['00', zero, zero]), ('long-hex', [zero+'00', zero, zero]),
            ('invalid-hex', ['gg'*8, zero, zero]), ('hex-whitespace', [' '*16, zero, zero]),
            ('numeric-entry', [0, zero, zero]), ('boolean-entry', [False, zero, zero]),
            ('null-entry', [None, zero, zero]),
            ('nan', [struct.pack('<d', float('nan')).hex(), zero, zero]),
            ('infinity', [zero, struct.pack('<d', float('inf')).hex(), zero]),
            ('negative-infinity', [zero, zero, struct.pack('<d', -float('inf')).hex()]),
        )
        cases = [
            ('components-null', None, 'components'),
            ('components-object', {}, 'components'),
            ('components-short', parts[:-1], 'components'),
            ('component-nonobject', [7, *parts[1:]], 'components/0'),
            ('component-id-type', [dict(parts[0], id=7), *parts[1:]], 'components/0/id'),
            ('translation-missing', [{k: v for k, v in parts[0].items() if k != 'translationM'}, *parts[1:]],
             'components/0/translationM'),
            *[(label, [dict(parts[0], translationM=value), *parts[1:]], 'components/0/translationM')
              for label, value in translations],
        ]
        root = self.artifact
        for label, components, field in cases:
            with self.subTest(case=label):
                self.artifact = root/label
                self.artifact.mkdir()
                doc = json.loads(original)
                doc['components'] = components
                self.retain('assembly.canonical.json', json.dumps(doc).encode())
                result = self.invoke('quality', '--executable', str(self.executable), '--package', str(self.directory))
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(('assembly.canonical.json/'+field).encode(), result.stderr)
                self.assertNotIn(b'Traceback', result.stderr)
        self.artifact = root

    def test_existing_output_is_preserved(self) -> None:
        # Given an existing export; When exporting there; Then refuse without overwriting canonical bytes.
        before = {file.relative_to(self.directory).as_posix(): p.sha(file)
                  for file in self.directory.rglob('*') if file.is_file()}
        p.write_json(self.artifact/'before-existing-output.json', before)
        result = self.invoke('export-studio', '--executable', str(self.executable), '--output', str(self.directory))
        after = {file.relative_to(self.directory).as_posix(): p.sha(file)
                 for file in self.directory.rglob('*') if file.is_file()}
        p.write_json(self.artifact/'after-existing-output.json', after)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(after, before)


if __name__ == '__main__':
    unittest.main()
