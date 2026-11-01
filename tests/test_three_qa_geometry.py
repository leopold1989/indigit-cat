"""Task19 adapter boundary tests; fixture binaries are never executed."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -s -B -m unittest tests.test_three_qa_geometry -v.
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import three_qa as qa, three_qa_geometry as geometry


class ExporterBindingTests(unittest.TestCase):
    def setUp(self) -> None:
        if base := os.environ.get('THREE_QA_TEST_EVIDENCE'):
            Path(base).mkdir(parents=True, exist_ok=True)
            self.directory = Path(tempfile.mkdtemp(prefix='geometry-binding-', dir=base))
        else:
            temporary = tempfile.TemporaryDirectory(prefix='geometry-binding-')
            self.addCleanup(temporary.cleanup)
            self.directory = Path(temporary.name)
        self.root = (self.directory / 'checkout').resolve()
        (self.root / 'src').mkdir(parents=True)
        (self.root / 'src/geometry_export.cpp').write_text('fixture native source; never built', encoding='utf-8')
        self.build = self.root / '.omo/build/candidate'
        self.build.mkdir(parents=True)
        self.binary = self.build / 'vehicle_geometry_export.exe'
        self.binary.write_bytes(b'fixture identity only; NEVER EXECUTE')
        self.compiler = self.build / 'compiler.exe'
        self.compiler.write_bytes(b'fixture compiler identity only; NEVER EXECUTE')
        self.cache = self.build / 'CMakeCache.txt'
        self.cache.write_text('CMAKE_HOME_DIRECTORY:INTERNAL=' + str(self.root) + '\n'
            'CMAKE_CXX_COMPILER:STRING=' + str(self.compiler) + '\n', encoding='utf-8')
        self.recipe_path = self.root / '.omo/native-build.json'
        self.recipe = {'sourceRoot': str(self.root), 'sources': qa.native_inventory(self.root),
            'compiler': qa.identity(self.compiler), 'cache': qa.identity(self.cache),
            'binaries': {'vehicle_geometry_export': qa.identity(self.binary)}}
        self.context = {'schema': 'three-qa-context-1', 'checkoutRoot': str(self.root),
            'evidenceRoot': str(self.root / '.omo/evidence'), 'candidate': {'sources': qa.source_inventory(self.root)},
            'tools': {'python': qa.identity(qa.PYTHON), 'compiler': qa.identity(self.compiler)},
            'task19': {'nativeBuildRoot': str(self.build)}}
        self.path = self.root / '.omo/context.json'

    def runner(self) -> qa.Runner:
        qa.write_json(self.recipe_path, self.recipe)
        self.context['native'] = {'receipt': qa.identity(self.recipe_path)}
        qa.write_json(self.path, self.context)
        return qa.Runner(self.path, 19, 'adapter-boundary')

    def rejected(self, runner: qa.Runner) -> None:
        # No command seam is mocked: binding rejection must happen before any launch.
        with self.assertRaises((qa.QaError, KeyError)):
            geometry.run(runner, 'failure')
        self.assertEqual(runner.report['commands'], [])
        self.assertFalse((runner.directory / 'first').exists())
        qa.write_json(runner.directory / 'boundary-observations.json', runner.report)

    def test_complete_binding_resolves_only_the_explicit_owned_binary(self) -> None:
        # Given a complete fixture binding; When resolving; Then no binary runs.
        runner = self.runner()
        self.assertEqual(geometry.exporter(runner), str(self.binary))
        self.assertEqual(runner.report['commands'], [])
        self.assertEqual(runner.report['nativeBuild'], self.context['native']['receipt'])

    def test_foreign_native_origin_is_rejected_before_actions(self) -> None:
        # Given a re-signed receipt from NATIVE; When dispatching; Then no export.
        self.recipe['sourceRoot'] = str(self.directory / 'NATIVE')
        self.rejected(self.runner())

    def test_unregistered_source_change_is_rejected_before_actions(self) -> None:
        # Given frozen candidate hashes; When source bytes change; Then no export.
        runner = self.runner()
        (self.root / 'src/geometry_export.cpp').write_text('new bytes', encoding='utf-8')
        self.rejected(runner)

    def test_dirty_native_build_is_rejected_even_when_candidate_is_refreshed(self) -> None:
        # Given an old native build; When only candidate hashes refresh; Then reject.
        (self.root / 'src/geometry_export.cpp').write_text('new unbuilt source', encoding='utf-8')
        self.context['candidate']['sources'] = qa.source_inventory(self.root)
        self.rejected(self.runner())

    def test_stale_executable_is_rejected_before_actions(self) -> None:
        # Given a pinned build; When executable bytes change; Then no launch.
        runner = self.runner()
        self.binary.write_bytes(b'replaced executable')
        self.rejected(runner)

    def test_foreign_binary_cannot_be_relabelled_by_hash(self) -> None:
        # Given matching bytes outside the build; When re-signed; Then path rejects.
        foreign = self.root / '.omo/foreign.exe'
        foreign.write_bytes(self.binary.read_bytes())
        self.recipe['binaries']['vehicle_geometry_export'] = qa.identity(foreign)
        self.rejected(self.runner())

    def test_stale_cache_and_wrong_rebound_source_are_both_rejected(self) -> None:
        # Given native config provenance; When cache is altered; Then no action.
        runner = self.runner()
        self.cache.write_text('CMAKE_HOME_DIRECTORY:INTERNAL=' + str(self.directory) + '\n'
            'CMAKE_CXX_COMPILER:FILEPATH=' + str(self.compiler) + '\n', encoding='utf-8')
        self.rejected(runner)
        self.recipe['cache'] = qa.identity(self.cache)
        self.rejected(self.runner())

    def test_rebound_wrong_compiler_in_cache_is_rejected(self) -> None:
        # Given matching cache bytes; When the compiler is foreign; Then reject.
        self.cache.write_text('CMAKE_HOME_DIRECTORY:INTERNAL=' + str(self.root) + '\n'
            'CMAKE_CXX_COMPILER:FILEPATH=' + str(self.directory / 'foreign.exe') + '\n', encoding='utf-8')
        self.recipe['cache'] = qa.identity(self.cache)
        self.rejected(self.runner())

    def test_wrong_python_tool_is_rejected_before_actions(self) -> None:
        # Given a different but hash-bound tool; When dispatching; Then reject.
        self.context['tools']['python'] = qa.identity(self.compiler)
        self.rejected(self.runner())

    def test_changed_context_receipt_is_rejected_before_actions(self) -> None:
        # Given an already loaded context; When its bytes change; Then reject.
        runner = self.runner()
        self.path.write_text('{}', encoding='utf-8')
        self.rejected(runner)

    def test_unknown_case_is_rejected_before_binding_or_output(self) -> None:
        # Given any bound fixture; When case is unknown; Then no fallback.
        runner = self.runner()
        with self.assertRaises(qa.QaError):
            geometry.run(runner, 'PASS')
        self.assertEqual(runner.report['commands'], [])
        self.assertFalse((runner.directory / 'first').exists())

    def test_wrong_head_stops_central_preflight_before_geometry_dispatch(self) -> None:
        # Given a fake checkout with a different HEAD; When centrally dispatched;
        # Then preflight stops before any native action, regardless of routing.
        self.context.update(head='0' * 40, branch='fixture', driveMappings={})
        self.context['tools'].update(node=qa.identity(qa.NODE),
            git=qa.identity(Path('C:/Program Files/Git/cmd/git.exe')))
        runner = self.runner()
        with patch.object(qa, 'ROOT', self.root), patch.object(Path, 'cwd', return_value=self.root), \
             patch.object(qa, 'drive_mappings', return_value={}), \
             patch.object(runner, 'command', return_value=b'1' * 40 + b'\n') as command:
            code = runner.execute(19, 'failure')
        self.assertEqual(code, 1)
        self.assertEqual(runner.report['error'], 'assertion failed: HEAD')
        self.assertEqual([call.args[0][1:] for call in command.call_args_list],
                         [['rev-parse', 'HEAD'], ['branch', '--show-current']])
        self.assertFalse((runner.directory / 'first').exists())


class QualityBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.binding = ExporterBindingTests()
        self.binding.setUp()
        self.addCleanup(self.binding.doCleanups)
        self.runner = self.binding.runner()
        # Structural adapter input only; this is never a native/geometry PASS.
        self.report = {'schema': 'studio-quality-1', 'status': 'UNKNOWN', 'solverReady': False,
            'mapEligible': False, 'scientificValidation': 'blocked', 'checks': [
                {'name': name, 'status': 'PASS', 'witness': 'fixture/' + name} for name in (
                    'Float64JSONRoundtrip', 'OBJRoundtrip', 'STLRoundtrip', 'STLNormals', 'patchCoverage',
                    'sourceBinding', 'currentCanonicalMaster', 'auditInputBinding', 'exportPackageHash',
                    'executableBinding', 'exportFileCoverage', 'exportFileBytes', 'canonicalDomain',
                    'payloadCoverage', 'payloadBytes', 'scientificBufferBinding', 'nativeManifestAuthority',
                    'engineeringAssembly', 'frozenAssembly', 'SIUnits', 'solverGate', 'faceRecords',
                    'closedOrientedManifold', 'degenerateDuplicate', 'selfAndBoundaryIntersection')] + [
                {'name': name, 'status': 'UNKNOWN', 'witness': 'fixture/' + name} for name in (
                    'fullSteeringSuspension', 'hoodPowerPackaging', 'engine720Cycle')] + [
                {'name': 'solverCondition', 'status': 'UNKNOWN', 'witness': 'configuration.json/' + field}
                for field in ('Q_m', 'referenceArea_m2', 'referenceLength_m', 'rho_kg_m3', 'nu_m2_s',
                              'groundMotion', 'wheelAngularVelocity_rad_s')]}

    def test_complete_unknown_boundary_keeps_science_unadmitted(self) -> None:
        # Given complete structural UNKNOWN input; When checked; Then admit no science.
        geometry.check_quality(self.runner, self.report)
        self.assertFalse(self.report['solverReady'])
        self.assertFalse(self.report['mapEligible'])
        self.assertEqual(self.report['scientificValidation'], 'blocked')
        self.assertTrue(all(row['passed'] for row in self.runner.report['assertions']))

    def test_unqualified_science_or_solver_admission_is_rejected(self) -> None:
        # Given forged readiness; When evaluating; Then every false admission fails.
        for field, value in (('status', 'PASS'), ('scientificValidation', 'validated'),
                             ('solverReady', True), ('mapEligible', True)):
            with self.subTest(field=field):
                report = copy.deepcopy(self.report)
                report[field] = value
                with self.assertRaises(qa.QaError):
                    geometry.check_quality(self.runner, report)

    def test_missing_roundtrip_or_unknown_witness_is_rejected(self) -> None:
        # Given incomplete evidence; When evaluating; Then a verdict word cannot pass.
        for name in ('OBJRoundtrip', 'STLRoundtrip', 'STLNormals', 'patchCoverage', 'closedOrientedManifold',
                     'selfAndBoundaryIntersection', 'fullSteeringSuspension', 'hoodPowerPackaging', 'engine720Cycle'):
            with self.subTest(name=name):
                report = copy.deepcopy(self.report)
                report['checks'] = [c for c in report['checks'] if c['name'] != name]
                with self.assertRaises(qa.QaError):
                    geometry.check_quality(self.runner, report)

    def test_geometric_fail_cannot_be_hidden_under_unknown_status(self) -> None:
        # Given UNKNOWN overall but a failed native face; When evaluating; Then reject.
        report = copy.deepcopy(self.report)
        report['checks'].append({'name': 'closedOrientedManifold', 'status': 'FAIL', 'witness': 'triangles.u32le/face/[0]'})
        with self.assertRaises(qa.QaError):
            geometry.check_quality(self.runner, report)

    def test_missing_physical_condition_cannot_disappear_from_unknown_report(self) -> None:
        # Given all labels but a missing Q field; When evaluating; Then reject.
        report = copy.deepcopy(self.report)
        report['checks'] = [c for c in report['checks'] if c['witness'] != 'configuration.json/Q_m']
        with self.assertRaises(qa.QaError):
            geometry.check_quality(self.runner, report)

    def test_all_matching_checks_must_pass_not_only_first_duplicate(self) -> None:
        # Given a passing row and forged duplicate; When evaluating; Then reject.
        report = copy.deepcopy(self.report)
        report['checks'].append({'name': 'OBJRoundtrip', 'status': 'UNKNOWN', 'witness': 'surface.obj'})
        with self.assertRaises(qa.QaError):
            geometry.check_quality(self.runner, report)


class ComponentPartitionTests(unittest.TestCase):
    def test_delivered_quality_cli_cases_are_all_executed_exactly_once(self) -> None:
        # Given the actual integrated suite; When partitioned; Then no case is lost.
        from tools.body_geometry.test_quality import StudioQualityTests
        actual = {'tools.body_geometry.test_quality.StudioQualityTests.' + name
                  for name in unittest.defaultTestLoader.getTestCaseNames(StudioQualityTests)}
        happy, failure = geometry.test_names('happy'), geometry.test_names('failure')
        self.assertEqual(set(happy) | set(failure), actual)
        self.assertFalse(set(happy) & set(failure))
        self.assertTrue(happy)
        self.assertTrue(failure)


class RoundtripBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        fixture = ExporterBindingTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.runner = fixture.runner()
        self.reference, self.current = self.runner.directory / 'retained', self.runner.directory / 'current'
        self.reference.mkdir()
        self.current.mkdir()
        # Deliberately non-native boundary fixture; only rejection is exercised.
        files = []
        for name in ('vertices.f64le', 'triangles.u32le', 'assembly.canonical.json',
                     'scientific.canonical.json', 'appearance.canonical.json'):
            raw = b'not native geometry; must never reach the Node consumer'
            if name == 'assembly.canonical.json':
                raw = b'{"components":[{"id":"boundary-fixture","translationM":[0,0,0]}]}'
            (self.reference / name).write_bytes(raw)
            (self.current / name).write_bytes(raw)
            binding = qa.identity(self.reference / name)
            files.append({'path': name, 'sha256': binding['sha256'], 'byteLength': binding['bytes']})
        qa.write_json(self.reference / 'package.canonical.json', {'files': files, 'manifest': {}})
        (self.reference / 'qt.json').write_bytes(b'{}')
        self.runner.context['task19'].update(qtReference=qa.identity(self.reference / 'package.canonical.json'),
                                            qtCoordinates=qa.identity(self.reference / 'qt.json'))

    def test_changed_vertex_buffer_is_rejected_before_node_actions(self) -> None:
        # Given independently bound retained bytes; When fresh bytes differ; Then reject.
        (self.current / 'vertices.f64le').write_bytes(b'different fresh coordinates')
        with self.assertRaises(qa.QaError):
            geometry.roundtrip(self.runner, self.current)
        self.assertEqual(self.runner.report['commands'], [])
        self.assertFalse((self.runner.directory / 'consumer').exists())

    def test_different_component_transform_is_rejected_before_node_actions(self) -> None:
        # Given identical indexed buffers; When component transforms differ; Then reject.
        doc = json.loads((self.current / 'assembly.canonical.json').read_bytes())
        doc['components'][0]['translationM'][0] = 1
        qa.write_json(self.current / 'assembly.canonical.json', doc)
        with self.assertRaises(qa.QaError):
            geometry.roundtrip(self.runner, self.current)
        self.assertEqual(self.runner.report['commands'], [])

    def test_stale_retained_payload_is_rejected_before_node_actions(self) -> None:
        # Given an independently pinned package; When its member changes; Then reject.
        (self.reference / 'triangles.u32le').write_bytes(b'changed retained indices')
        with self.assertRaises(qa.QaError):
            geometry.roundtrip(self.runner, self.current)
        self.assertEqual(self.runner.report['commands'], [])


if __name__ == '__main__':
    unittest.main()
