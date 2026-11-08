"""Task16 actual shipping-main inspection entry; no historical publication fallback."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING

from tools import three_qa as qa

if TYPE_CHECKING:
    from tools.three_qa import Runner


def publication(root: Path, context: dict) -> dict:
    """Bind the configured publication to current native inputs before any browser starts."""
    settings = context.get('task16')
    if not isinstance(settings, dict):
        raise qa.QaError('Task16 requires explicit current publication settings')
    if settings.get('browserTransport', 'pipe') not in ('pipe', 'loopback'):
        raise qa.QaError('Task16 browser transport must be pipe or explicit loopback')
    binding = settings['launchConfig']
    qa.require_file(binding)
    config = json.loads(Path(binding['path']).read_bytes())
    allowed = {'WORKBENCH_GEOMETRY_ADMISSION', 'WORKBENCH_GEOMETRY_ADMISSION_SHA256',
               'WORKBENCH_DISPLAY_ADMISSION', 'WORKBENCH_DISPLAY_ADMISSION_SHA256'}
    if set(config) != allowed:
        raise qa.QaError('Task16 launch config only selects pinned geometry/display publications')
    recipe = json.loads(Path(context['native']['receipt']['path']).read_bytes())
    qa.require_native_sources(root, recipe['sources'])
    descriptors = {}
    for kind in ('GEOMETRY', 'DISPLAY'):
        path = Path(config['WORKBENCH_' + kind + '_ADMISSION'])
        if not path.is_absolute():
            raise qa.QaError('Task16 descriptor path must be absolute')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != config['WORKBENCH_' + kind + '_ADMISSION_SHA256']:
            raise qa.QaError('Task16 descriptor pin mismatch')
        descriptors[kind] = json.loads(raw)
    geometry, display = descriptors['GEOMETRY'], descriptors['DISPLAY']
    if (geometry.get('schema') != 'workbench-native-geometry-admission-1'
            or display.get('schema') != 'workbench-native-display-admission-1'
            or display.get('body') != geometry.get('trust')):
        raise qa.QaError('Task16 requires same-body native publication descriptors')
    for kind, binary in (('GEOMETRY', 'vehicle_geometry_export'), ('DISPLAY', 'vehicle_studio_display_export')):
        producer = descriptors[kind]['producer']
        if producer.get('buildScope') != 'NATIVE' or producer['executableSha256'] != recipe['binaries'][binary]['sha256']:
            raise qa.QaError('Task16 publication producer differs from registered current binary')
    if display['producer']['qtExecutableSha256'] != recipe['binaries']['vehicle_desktop']['sha256']:
        raise qa.QaError('Task16 Qt proof belongs to another native binary')
    source_files = display.get('sourceFiles')
    if not isinstance(source_files, list) or not source_files:
        raise qa.QaError('Task16 display publication source files are required')
    if not any(isinstance(source, dict) and source.get('path') == 'include/vehicle/tunnel_presentation.hpp'
               for source in source_files):
        raise qa.QaError('Task16 display publication must bind tunnel_presentation.hpp')
    for source in source_files:
        source_path = qa.owned_path(root, root / source['path'])
        qa.require_file({**source, 'path': str(source_path)})
    asset_root, identity_binding = display.get('assetRoot'), display.get('identity')
    if (not isinstance(asset_root, str) or not Path(asset_root).is_absolute()
            or not isinstance(identity_binding, dict) or set(identity_binding) != {'bytes', 'sha256'}):
        raise qa.QaError('Task16 display publication identity binding is required')
    identity_path = Path(asset_root) / 'identity.json'
    qa.require_file({**identity_binding, 'path': str(identity_path)})
    identity = json.loads(identity_path.read_bytes())
    if not isinstance(identity, dict):
        raise qa.QaError('Task16 display publication identity must be an object')
    inputs = identity.get('sourceFingerprintInputPaths')
    if not isinstance(inputs, list) or inputs.count('include/vehicle/tunnel_presentation.hpp') != 1:
        raise qa.QaError('Task16 display fingerprint must include tunnel_presentation.hpp')
    return config


def capture_cleanup(runner: Runner) -> None:
    browser = runner.directory / 'browser'
    def read_object(path: Path) -> dict:
        try:
            data = json.loads(path.read_bytes())
            if not isinstance(data, dict):
                raise ValueError('cleanup evidence is not an object')
            return data
        except (OSError, ValueError) as error:
            return {'confirmed': False, 'error': str(error)}

    scene_result = read_object(runner.directory / 'scene-result.json')
    if browser.exists():
        browser_cleanup = read_object(browser / 'cleanup.json')
    elif scene_result.get('browserAttempted') is False:
        browser_cleanup = {'confirmed': True, 'profileRemoved': True, 'notStarted': True}
    else:
        browser_cleanup = {'confirmed': False, 'error': 'browser launch and cleanup are unconfirmed'}
    server_cleanup = scene_result.get('serverCleanup')
    if not isinstance(server_cleanup, dict):
        server_cleanup = {'confirmed': False, 'error': 'server cleanup evidence missing or invalid'}
    cleanup = runner.report['cleanup']
    cleanup['task16'] = {'browser': browser_cleanup, 'server': server_cleanup}
    cleanup['confirmed'] = (cleanup.get('confirmed') is True
                            and browser_cleanup.get('confirmed') is True
                            and browser_cleanup.get('profileRemoved') is True
                            and server_cleanup.get('confirmed') is True)


def run(runner: Runner, case: str) -> None:
    qa.resolve_case(16, case)
    publication(runner.root, runner.context)
    settings = runner.context['task16']
    owner = qa.owned_path(runner.root / '.omo/build/task-16-qa', Path(settings['buildRoot']))
    owner.mkdir(parents=True, exist_ok=True)
    workbench = owner / (case + '-' + runner.directory.name)
    runner.check('Task16 output is new', workbench.exists(), False)
    counts = runner.directory / 'node-assertions'
    counts.mkdir()
    runner.environment.update(
        THREE_QA_CONTEXT=runner.report['context']['path'], THREE_QA_CASE=case,
        TASK16_ROOT=str(runner.root), TASK16_BUILD=str(workbench),
        TASK16_EVIDENCE=str(runner.directory), THREE_QA_NODE_ASSERTIONS=str(counts))
    try:
        raw = runner.command([
            runner.context['tools']['node']['path'], '--import', './workbench/tests/browser-driver.mjs',
            '--test', '--test-reporter=tap', 'workbench/tests/scene-tools.browser.test.mjs'],
            timeout=600)
    finally:
        capture_cleanup(runner)
    runner.report['tests'].append(qa.node_acceptance(raw.decode('utf-8'), counts))
    runner.check('Task16 exact actual-main browser scenario',
                 [row['name'] for row in qa.tap_tests(raw.decode('utf-8'))],
                 [f'task16 {case} actual shipping inspection'])
    result = json.loads((runner.directory / 'scene-result.json').read_bytes())
    runner.check('Task16 actual shipping entry', result['entry'], '/')
    runner.check('Task16 browser result', result['status'], 'PASS')
    runner.check('Task16 no physical experiment created', result['experimentCreated'], False)
    browser = runner.directory / 'browser'
    receipt = json.loads((browser / 'receipt.json').read_bytes())
    runner.check('Task16 actual browser assertions', bool(receipt['assertions']))
    runner.check('Task16 browser cleanup', receipt['cleanup']['confirmed'], True)
    runner.check('Task16 server cleanup', result['serverCleanup']['confirmed'], True)
    for row in receipt['assertions']:
        runner.check('Task16 browser ' + row['name'], row['observed'], row['expected'])
    screenshot = qa.identity(browser / 'screenshot.png')
    runner.report.update(ui=True, screenshot=screenshot, screenshotChecks=1 + len(receipt['screenshots']),
        scope='actual shipping inspection and failure retention; power unavailable without accepted native sample; not whole Task16 acceptance',
        wholeTaskAcceptance=False, scientificValidation='blocked')
    runner.report['cleanup']['task16'] = {'browser': receipt['cleanup'], 'server': result['serverCleanup']}
    runner.extra_artifact_roots.append(workbench)
