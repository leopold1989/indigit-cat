"""Task19 current-candidate geometry QA; UNKNOWN never admits solver inputs."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -s -B tools/three_qa.py --task 19
# --case happy|failure --context <absolute current execution-context.json>.
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from typing import TYPE_CHECKING, Final
import unittest

from tools import three_qa as qa

if TYPE_CHECKING:
    from tools.body_geometry.quality import QualityReport
    from tools.three_qa import Runner

PAYLOADS: Final = ('assembly.canonical.json', 'scientific.canonical.json', 'appearance.canonical.json',
                  'package.canonical.json', 'vertices.f64le', 'triangles.u32le')
ROUNDTRIP: Final = ('Float64JSONRoundtrip', 'OBJRoundtrip', 'STLRoundtrip', 'STLNormals', 'patchCoverage',
                    'sourceBinding', 'currentCanonicalMaster', 'auditInputBinding', 'exportPackageHash',
                    'executableBinding', 'exportFileCoverage', 'exportFileBytes', 'canonicalDomain',
                    'payloadCoverage', 'payloadBytes', 'scientificBufferBinding', 'nativeManifestAuthority',
                    'engineeringAssembly', 'frozenAssembly', 'SIUnits', 'solverGate', 'faceRecords',
                    'closedOrientedManifold', 'degenerateDuplicate', 'selfAndBoundaryIntersection')
UNKNOWN: Final = ('fullSteeringSuspension', 'hoodPowerPackaging', 'engine720Cycle', 'solverCondition')


def exporter(runner: Runner) -> str:
    """Recheck current primary build, cache, compiler and executable before use."""
    qa.require_file(runner.report['context'])
    qa.require_bindings(runner.context)
    qa.require_sources(runner.root, runner.context['candidate']['sources'])
    receipt = runner.context['native']['receipt']
    recipe = json.loads(Path(receipt['path']).read_bytes())
    runner.check('Task19 native origin is current ROOT', recipe['sourceRoot'], str(runner.root))
    qa.require_native_sources(runner.root, recipe['sources'])
    qa.require_bindings(recipe)
    runner.check('Task19 fixed Python', Path(runner.context['tools']['python']['path']).resolve() == qa.PYTHON.resolve())
    runner.check('Task19 compiler matches context', recipe['compiler'], runner.context['tools']['compiler'])
    build = qa.owned_path(runner.root / '.omo/build', Path(runner.context['task19']['nativeBuildRoot']))
    cache = recipe['cache']
    runner.check('Task19 bound CMake cache path', Path(cache['path']).resolve() == build / 'CMakeCache.txt')
    settings = [line.split('=', 1) for line in Path(cache['path']).read_text(encoding='utf-8').splitlines()
                if line and not line.startswith(('#', '//')) and '=' in line]
    for name, expected in (('CMAKE_HOME_DIRECTORY', runner.root),
                           ('CMAKE_CXX_COMPILER', Path(recipe['compiler']['path']).resolve())):
        values = [value for key, value in settings if key.split(':', 1)[0] == name]
        runner.check('Task19 unique CMake ' + name, len(values), 1)
        runner.check('Task19 CMake ' + name, Path(values[0]).resolve() == expected)
    binary = recipe['binaries']['vehicle_geometry_export']
    qa.owned_path(build, Path(binary['path']))
    qa.require_file(binary)
    runner.report['nativeBuild'] = receipt
    runner.report.setdefault('binaries', []).append(binary)
    return binary['path']


def check_quality(runner: Runner, report: QualityReport) -> None:
    """Require fresh complete geometry checks and keep every unresolved gate."""
    runner.check('Task19 quality schema', report['schema'], 'studio-quality-1')
    runner.check('Task19 quality is UNKNOWN', report['status'], 'UNKNOWN')
    for field in ('solverReady', 'mapEligible'):
        runner.check('Task19 ' + field, report[field], False)
    runner.check('Task19 science stays blocked', report['scientificValidation'], 'blocked')
    checks = report['checks']
    runner.check('Task19 zero geometric FAIL', bool(checks) and all(c['status'] in ('PASS', 'UNKNOWN') for c in checks))
    for name in ROUNDTRIP:
        selected = [c for c in checks if c['name'] == name]
        runner.check('Task19 actual ' + name, bool(selected) and all(c['status'] == 'PASS' and bool(c['witness']) for c in selected))
    for name in UNKNOWN:
        selected = [c for c in checks if c['name'] == name]
        runner.check('Task19 unresolved ' + name, bool(selected) and all(c['status'] == 'UNKNOWN' and bool(c['witness']) for c in selected))
    conditions = {c['witness'] for c in checks if c['name'] == 'solverCondition'}
    runner.check('Task19 all seven missing solver conditions', sorted(conditions),
                 sorted('configuration.json/' + field for field in ('Q_m', 'referenceArea_m2', 'referenceLength_m',
                   'rho_kg_m3', 'nu_m2_s', 'groundMotion', 'wheelAngularVelocity_rad_s')))


def export(runner: Runner, executable: str, name: str) -> Path:
    """Drive actual packaging and then re-audit the sealed package via its CLI."""
    package = runner.directory / name
    runner.check('Task19 fresh output ' + name, package.exists(), False)
    argv = [runner.context['tools']['python']['path'], '-s', '-B', '-m', 'tools.body_geometry']
    raw = runner.command([*argv, 'export-studio', '--executable', executable, '--output', str(package)], timeout=240)
    outer = json.loads(raw)
    runner.check('Task19 CLI returned actual export manifest', outer,
                 json.loads((package / 'export-manifest.json').read_bytes()))
    report = json.loads(runner.command([*argv, 'quality', '--executable', executable, '--package', str(package)],
                                      timeout=240, expected_exit=2))
    qa.write_json(runner.directory / (name + '-sealed-quality.json'), report)
    check_quality(runner, report)
    runner.check('Task19 audited executable', report['exportExecutableSha256'], qa.identity(Path(executable))['sha256'])
    runner.check('Task19 audited input vertices', report['nativeAudit']['verticesSha256'], qa.identity(package / 'vertices.f64le')['sha256'])
    runner.check('Task19 audited input triangles', report['nativeAudit']['trianglesSha256'], qa.identity(package / 'triangles.u32le')['sha256'])
    return package


def test_names(case: str) -> tuple[str, ...]:
    """Reuse delivered actual CLI negatives, with a disjoint UNKNOWN happy case."""
    qa.resolve_case(19, case)
    from tools.body_geometry.test_quality import StudioQualityTests
    names = unittest.defaultTestLoader.getTestCaseNames(StudioQualityTests)
    return tuple('tools.body_geometry.test_quality.StudioQualityTests.' + name for name in names
                 if (name == 'test_missing_conditions_keep_closed_surface_unknown') == (case == 'happy'))


def components(runner: Runner, case: str, package: Path, executable: str) -> None:
    """Run real existing methods inside the central owned, finite process tree."""
    names = test_names(case)
    runner.check('Task19 selected real component methods', bool(names))
    temporary = runner.directory / 'temporary'
    temporary.mkdir()
    runner.environment.update(BODY_GEOMETRY_EXPORT=executable, BODY_GEOMETRY_PACKAGE=str(package),
        BODY_GEOMETRY_TEST_EVIDENCE=str(runner.directory / 'components'), TEMP=str(temporary), TMP=str(temporary))
    artifact = runner.directory / 'component-assertions.json'
    runner.command([runner.context['tools']['python']['path'], '-s', '-B', str(runner.root / 'tools/three_qa.py'),
                    '--unittest', *names, '--assertions', str(artifact)], timeout=720)
    rows = json.loads(artifact.read_bytes())
    runner.report['tests'].extend(rows)
    runner.check('Task19 exact executed component methods', [row['name'] for row in rows], list(names))
    runner.check('Task19 every component passed with assertions',
                 bool(rows) and all(row['outcome'] == 'passed' and row['assertions'] > 0 for row in rows))


def roundtrip(runner: Runner, package: Path) -> None:
    """Run the delivered Three loader on fresh payloads and actual Qt coordinates."""
    binding = runner.context['task19']['qtCoordinates']
    qa.require_file(binding)
    reference = runner.context['task19']['qtReference']
    qa.require_file(reference)
    old = Path(reference['path']).parent
    runner.check('Task19 explicit retained Qt canonical package', Path(reference['path']).name, 'package.canonical.json')
    document = json.loads(Path(reference['path']).read_bytes())
    listed = {item['path']: item for item in document['files']}
    runner.check('Task19 retained Qt payload coverage', sorted(listed), sorted(set(PAYLOADS) - {'package.canonical.json'}))
    for name in sorted(listed):
        item = listed[name]
        qa.require_file({'path': str(old / name), 'sha256': item['sha256'], 'bytes': item['byteLength']})
    for name in ('vertices.f64le', 'triangles.u32le'):
        runner.check('Task19 actual Qt reference buffer equivalence ' + name,
                     (package / name).read_bytes() == (old / name).read_bytes())
    current_assembly = json.loads((package / 'assembly.canonical.json').read_bytes())
    retained_assembly = json.loads((old / 'assembly.canonical.json').read_bytes())
    runner.check('Task19 actual Qt component and rigid-transform equivalence',
                 current_assembly['components'], retained_assembly['components'])
    qa.write_json(runner.directory / 'qt-reference-comparison.json', {
        'retainedQtReference': reference, 'retainedQtCoordinates': binding,
        'retainedIdentity': document['manifest'],
        'freshRootIdentity': json.loads((package / 'manifest.json').read_bytes()),
        'comparedBuffers': [qa.identity(package / name) for name in ('vertices.f64le', 'triangles.u32le')],
        'componentTransformsEqual': True, 'rawSourceIdentitiesNormalized': False,
        'assetDescriptorAdopted': False})
    # A separate consumer input preserves the exported package's sealed file set.
    consumer = runner.directory / 'consumer'
    shutil.copytree(package, consumer)
    shutil.copyfile(binding['path'], consumer / 'qt-submitted-coordinates.float64.json')
    counts = runner.directory / 'node-assertions'
    counts.mkdir()
    runner.environment.update(TASK16_ASSETS=str(consumer), TASK16_EVIDENCE=str(runner.directory / 'three-roundtrip'),
                              THREE_QA_NODE_ASSERTIONS=str(counts))
    output = runner.command([runner.context['tools']['node']['path'], '--import', './workbench/tests/browser-driver.mjs',
        '--test', '--test-reporter=tap', '--test-name-pattern=native package preserves|every transformed triangle corner',
        'workbench/tests/geometry-loader.integration.ts'])
    runner.report['tests'].append(qa.node_acceptance(output.decode('utf-8'), counts))
    runner.check('Task19 both actual Three coordinate tests executed',
                 len(qa.tap_tests(output.decode('utf-8'))), 2)
    runner.report['qtCoordinates'] = binding


def run(runner: Runner, case: str) -> None:
    """Public Task19 entry; the central caller owns preflight and postflight."""
    qa.resolve_case(19, case)
    runner.report.update(scope='current ROOT engineering surface software QA only', fullTask19=False,
        solverReady=False, mapEligible=False, scientificValidation='UNKNOWN',
        geometryValidation='UNKNOWN: full steering/suspension, hood/power packaging and engine720 solid collision')
    executable = exporter(runner)
    if case == 'happy':
        qa.require_file(runner.context['task19']['qtCoordinates'])
        qa.require_file(runner.context['task19']['qtReference'])
    from tools.body_geometry.quality import ASSEMBLY_SOURCES, GEOMETRY_SOURCES
    identity = json.loads(runner.command([executable, '--studio-identity']))
    for names, actual in ((GEOMETRY_SOURCES, identity['geometry']['source']['inputSha256']),
                          (ASSEMBLY_SOURCES, identity['assembly']['sourceInputSha256'])):
        expected = hashlib.sha256(':'.join(qa.identity(runner.root / name)['sha256'] for name in names).encode('ascii')).hexdigest()
        runner.check('Task19 native compiled source ' + names[1], actual, expected)
    qa.write_json(runner.directory / 'native-identity.json', identity)
    first = export(runner, executable, 'first')
    match case:  # noqa: MATCH_OK -- external string case has an explicit rejection.
        case 'happy':
            second = export(runner, executable, 'second')
            for name in PAYLOADS:
                runner.check('Task19 repeat canonical bytes ' + name, (first / name).read_bytes() == (second / name).read_bytes())
            for field in ('scientificGeometryHash', 'assemblyHash', 'packageHash'):
                runner.check('Task19 repeat ' + field, json.loads((first / 'manifest.json').read_bytes())[field],
                             json.loads((second / 'manifest.json').read_bytes())[field])
            roundtrip(runner, first)
        case 'failure':
            output = runner.directory / 'open-hood'
            runner.command([executable, '--studio-export', str(output), '--hood-degrees', '10'], expected_exit=1)
            runner.check('Task19 open hood rejected before output', output.exists(), False)
        case _:
            raise qa.QaError('unknown Task19 case')
    components(runner, case, first, executable)
    # Recheck direct source/binary closure; central postflight checks HEAD/config/tools.
    exporter(runner)
    qa.write_json(runner.directory / 'geometry-observations.json', {
        'case': case, 'softwareScenarioComplete': True, 'fullTask19': False,
        'scientificValidation': 'UNKNOWN', 'solverReady': False, 'mapEligible': False,
        'assertions': runner.report['assertions'], 'tests': runner.report['tests']})
