"""Bounded Windows PowerShell 5.1 wrapper tests; no solver or systemd calls.

Run with fixed Python -B -m unittest tools.cfd.tests.test_wrapper_contract -v;
CFD_TEST_EVIDENCE must name an absolute, task-owned output directory.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest
import uuid
from typing import Final


REPO: Final = Path(__file__).resolve().parents[3]
WRAPPER: Final = REPO / 'tools/cfd/run-case.ps1'
FIXED_PYTHON: Final = Path('D:/数字汽车/tools/.venv/Scripts/python.exe')
POWERSHELL: Final = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
STUB: Final = '''import datetime, json, os, sys
started = datetime.datetime.now(datetime.timezone.utc).isoformat()
print(json.dumps({"argv": sys.argv, "orig_argv": sys.orig_argv,
    "cwd": os.getcwd(), "pid": os.getpid(), "parentPid": os.getppid(),
    "startUtc": started, "endUtc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "moduleFile": __file__, "executable": sys.executable,
    "requestedExit": int(os.environ["CFD_WRAPPER_STUB_EXIT"]),
    "dont_write_bytecode": sys.dont_write_bytecode,
    "flag": sys.flags.dont_write_bytecode,
    "env": os.environ.get("PYTHONDONTWRITEBYTECODE")}, ensure_ascii=True))
sys.exit(int(os.environ["CFD_WRAPPER_STUB_EXIT"]))
'''


@unittest.skipUnless(os.name == 'nt', 'Windows PowerShell 5.1 entrypoint')
class WrapperContractTests(unittest.TestCase):
    def setUp(self) -> None:
        evidence = Path(os.environ['CFD_TEST_EVIDENCE'])
        self.assertTrue(evidence.is_absolute())
        self.root = evidence / (self._testMethodName + '-' + uuid.uuid4().hex)
        self.root.mkdir(parents=True)
        self.job = self.root / 'job 中文 [literal];$(echo unsafe)&.json'
        self.env = dict(os.environ, PYTHONPYCACHEPREFIX=str(self.root / 'bytecode'))
        self.env.pop('PYTHONDONTWRITEBYTECODE', None)
        self.env.pop('PYTHONPATH', None)

    def invoke(self, label: str, arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
        argv = [str(POWERSHELL), '-NoLogo', '-NoProfile', '-NonInteractive',
                '-ExecutionPolicy', 'Bypass', '-File', str(WRAPPER), *arguments]
        started = datetime.now(timezone.utc).isoformat()
        with subprocess.Popen(argv, cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as process:
            timed_out = False
            try:
                stdout, stderr = process.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate(timeout=5)
                timed_out = True
            receipt = {'argv': argv, 'cwd': str(self.root), 'pid': process.pid,
                       'startUtc': started, 'endUtc': datetime.now(timezone.utc).isoformat(),
                       'exit': process.returncode, 'timedOut': timed_out,
                       'stdout': label + '.stdout.bin', 'stderr': label + '.stderr.bin',
                       'environment': {key: self.env.get(key) for key in
                                       ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX',
                                        'PYTHONPATH', 'CFD_WRAPPER_STUB_EXIT')}}
        (self.root / receipt['stdout']).write_bytes(stdout)
        (self.root / receipt['stderr']).write_bytes(stderr)
        (self.root / (label + '.process.json')).write_text(
            json.dumps(receipt, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
        self.assertFalse(timed_out, receipt)
        return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)

    def stub(self) -> None:
        package = self.root / 'stub/tools/cfd'
        package.mkdir(parents=True)
        (package.parent / '__init__.py').write_text('', encoding='utf-8')
        (package / '__init__.py').write_text('', encoding='utf-8')
        (package / 'job.py').write_text(STUB, encoding='utf-8')
        self.env.update(PYTHONPATH=str(package.parents[1]), CFD_WRAPPER_STUB_EXIT='0')

    def arguments(self, action: str) -> list[str]:
        return ['-Action', action, '-Job', str(self.job), '-Python', str(FIXED_PYTHON)]

    def test_all_actions_preserve_argv_cwd_bytecode_flag_and_exit(self) -> None:
        self.stub()
        for action, code in (('preflight', 3), ('start', 6), ('status', 0),
                             ('cancel', 8), ('continue', 124)):
            with self.subTest(action=action):
                self.env['CFD_WRAPPER_STUB_EXIT'] = str(code)
                proc = self.invoke(action, self.arguments(action))
                self.assertEqual(proc.returncode, code, proc.stderr)
                observed = json.loads(proc.stdout)
                self.assertEqual(observed['orig_argv'][1:],
                                 ['-B', '-m', 'tools.cfd.job', action, '--job', str(self.job)])
                self.assertEqual(observed['argv'][1:], [action, '--job', str(self.job)])
                self.assertEqual(Path(observed['cwd']), REPO)
                self.assertEqual(Path(observed['moduleFile']), self.root / 'stub/tools/cfd/job.py')
                self.assertEqual(Path(observed['executable']), FIXED_PYTHON)
                self.assertTrue(observed['dont_write_bytecode'])
                self.assertEqual(observed['flag'], 1)
                self.assertIsNone(observed['env'])
        self.assertEqual(list(self.root.rglob('*.pyc')), [])

    def test_inherited_bytecode_environment_is_observed(self) -> None:
        self.stub()
        self.env['PYTHONDONTWRITEBYTECODE'] = '1'
        proc = self.invoke('environment', self.arguments('status'))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        observed = json.loads(proc.stdout)
        self.assertEqual(observed['env'], '1')
        self.assertTrue(observed['dont_write_bytecode'])
        self.assertIn('-B', observed['orig_argv'])

    def test_invalid_action_is_rejected_before_python(self) -> None:
        self.stub()
        proc = self.invoke('invalid-action', self.arguments('solve'))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b'ParameterArgumentValidationError', proc.stderr)
        self.assertEqual(proc.stdout, b'')

    def test_relative_paths_are_rejected_before_python(self) -> None:
        self.stub()
        for index, label, message in ((3, 'relative-job', b'Job must be an absolute JSON path'),
                                      (5, 'relative-python', b'Python must be an explicit verified absolute path')):
            arguments = self.arguments('status')
            arguments[index] = 'relative.json'
            proc = self.invoke(label, arguments)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(message, proc.stderr)
            self.assertEqual(proc.stdout, b'')

    def test_required_parameters_have_no_implicit_defaults(self) -> None:
        self.stub()
        for offset, label in ((0, 'missing-action'), (2, 'missing-job'), (4, 'missing-python')):
            arguments = self.arguments('status')
            del arguments[offset:offset + 2]
            proc = self.invoke(label, arguments)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, b'')

    def test_schema1_remains_readonly_for_every_action(self) -> None:
        legacy = {'schemaVersion': 1, 'taskId': 'wrapper-legacy', 'generatedAt': '2026-10-24',
                  'status': 'completed', 'scientificState': 'unvalidated', 'case': {},
                  'environment': {}, 'steps': {}, 'qualityGate': {}}
        raw = json.dumps(legacy).encode('utf-8')
        self.job.write_bytes(raw)
        for action, code in (('status', 0), ('preflight', 3), ('start', 2), ('cancel', 2), ('continue', 2)):
            with self.subTest(action=action):
                proc = self.invoke(action, self.arguments(action))
                self.assertEqual(proc.returncode, code, proc.stderr)
                data = json.loads(proc.stdout)
                if action in ('status', 'preflight'):
                    self.assertTrue(data['readOnly'])
                    self.assertFalse(data['autoUpgrade'])
                    self.assertEqual(data['rawSha256'], hashlib.sha256(raw).hexdigest())
                else:
                    self.assertIn('Schema1 is read-only', data['reason'])
                self.assertEqual(self.job.read_bytes(), raw)

    def test_bad_job_json_has_structured_failure(self) -> None:
        self.job.write_bytes(b'{')
        proc = self.invoke('bad-json', self.arguments('preflight'))
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)['code'], 'InvalidJson')
        self.assertEqual(self.job.read_bytes(), b'{')

    def test_unconfigured_job_routes_same_service_without_starting_work(self) -> None:
        from tools.cfd.tests.test_job_contract import fixture

        package = self.root / 'package'
        package.mkdir()
        self.job, _ = fixture(package)
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in package.iterdir()}
        for action, code in (('preflight', 3), ('start', 3), ('status', 0), ('cancel', 8), ('continue', 3)):
            with self.subTest(action=action):
                proc = self.invoke(action, self.arguments(action))
                self.assertEqual(proc.returncode, code, proc.stderr)
                data = json.loads(proc.stdout)
                self.assertEqual(data['action'], action)
                if action in ('preflight', 'start'):
                    self.assertEqual(data['solverLaunches'], 0)
                    self.assertTrue(data['blockers'])
                    self.assertFalse(data['environmentActionPreparation']['applied'])
                if action == 'cancel':
                    self.assertEqual(data['signalsSent'], 0)
                if action == 'continue':
                    self.assertFalse(data['newRunCreated'])
                self.assertEqual({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in package.iterdir()}, before)

    def test_readme_documents_only_current_explicit_commands(self) -> None:
        text = (REPO / 'tools/cfd/README.md').read_text(encoding='utf-8')
        for action in ('preflight', 'start', 'status', 'cancel', 'continue'):
            self.assertIn(f'-Action {action} -Job $JobPath -Python $FixedPython', text)
        for obsolete in ('-CasePath', '-CaseName', '-Solver', '-SkipCheckMesh', '-KeepWork', '-ManifestDir', '-WorkRoot'):
            self.assertNotIn(obsolete, text)


if __name__ == '__main__':
    unittest.main()
