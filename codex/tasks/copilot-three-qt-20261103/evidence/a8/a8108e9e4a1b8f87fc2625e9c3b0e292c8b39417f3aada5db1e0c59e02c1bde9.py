"""Drive the registered Task20 handler locally, without full/native preflight."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
if Path.cwd() != ROOT:
    raise RuntimeError('Explicit assigned ROOT cwd required')
sys.path.insert(0, str(ROOT))
from tools import three_qa as qa
from tools import three_qa_cfd as handler
from tools.cfd import contracts

E = Path(__file__).resolve().parent


class LocalRunner:
    def __init__(self, directory: Path):
        self.root, self.directory = ROOT, directory
        self.environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        self.report = {'tests': [], 'assertions': [], 'commands': [], 'fullHarnessExecuted': False,
                       'scope': 'registered handler with real local Python commands only'}
        dependency = directory / 'synthetic-dependencies.json'
        dependency.write_bytes(contracts.encoded([{'path': '/usr/bin/python3.12',
            'resolved': '/usr/bin/python3.12', 'bytes': 1, 'sha256': 'a' * 64}]))
        request = directory / 'synthetic-request.json'
        request.write_bytes(contracts.encoded({'purpose': 'runtime-proof-only',
            'jobId': 'd1a59d18-a680-4f90-a433-81854cc0ec25',
            'runId': '550629eb-83d6-4266-865c-62d8442fb7f2', 'generation': 0,
            'nonce': '131a9847-68c7-4c68-b071-2d7c29f9c3df',
            'maintainerRole': 'software fixture only; not a maintainer registration',
            'sourceRoot': str(ROOT), 'windowsRoot': str(directory / 'never-applied'),
            'dependencyInput': {'path': str(dependency), 'sha256': qa.identity(dependency)['sha256']},
            'workload': {'fileBytes': 65536, 'fileCount': 8, 'directoryCount': 4,
                'entriesPerDirectory': 32, 'blockBytes': 4096, 'metadataBlocks': 1024,
                'inodeBytes': 256, 'inodeReserve': 16}}))
        self.context = {'tools': {'python': {'path': sys.executable}},
                        'inputs': {'task20Request': qa.identity(request)}}

    def check(self, name: str, observed, expected=True) -> None:
        passed = type(observed) is type(expected) and observed == expected
        self.report['assertions'].append({'name': name, 'passed': passed,
                                         'observed': observed, 'expected': expected})
        if not passed:
            raise AssertionError(name)

    def command(self, argv: list[str], expected_exit: int = 0) -> bytes:
        if Path(argv[0]) != Path(sys.executable):
            raise RuntimeError('Only the fixed local Python is allowed')
        stem = self.directory / ('command-' + str(len(self.report['commands']) + 1))
        invocation = ['rtk', *argv]
        child = subprocess.run(invocation, cwd=ROOT, env=self.environment,
                               capture_output=True, timeout=120)
        stem.with_suffix('.stdout.bin').write_bytes(child.stdout)
        stem.with_suffix('.stderr.bin').write_bytes(child.stderr)
        record = {'argv': invocation, 'cwd': str(ROOT), 'exit': child.returncode,
                  'expectedExit': expected_exit, 'stdout': qa.identity(stem.with_suffix('.stdout.bin')),
                  'stderr': qa.identity(stem.with_suffix('.stderr.bin'))}
        self.report['commands'].append(record)
        stem.with_suffix('.json').write_bytes(contracts.encoded(record))
        if child.returncode != expected_exit:
            raise RuntimeError('Unexpected command exit; retained ' + str(stem))
        return child.stdout


for case in ('happy', 'failure'):
    target = E / ('registered-local-' + case)
    if target.exists():
        raise RuntimeError('Never replace an earlier receipt')
    with tempfile.TemporaryDirectory(prefix='t20qa-') as temporary:
        root = Path(temporary).resolve()
        if not root.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise RuntimeError('Unsafe fixture cleanup scope')
        runner = LocalRunner(root)
        try:
            handler.run(runner, case)
            runner.report.update(exit=0, localHandlerCompleted=True)
        finally:
            runner.report.update(fixturePathMapping={'original': str(root), 'captured': str(target)},
                actualRuntimeProof=False, runtimeReady=False, fullTask20=False, fullTask25=False)
            (root / 'receipt.json').write_bytes(contracts.encoded(runner.report))
            shutil.copytree(root, target)
    print(json.dumps({'case': case, 'receipt': str(target / 'receipt.json'),
                      'tests': len(runner.report['tests']), 'assertions': len(runner.report['assertions']),
                      'exit': runner.report['exit'], 'actualRuntimeProof': False}))
