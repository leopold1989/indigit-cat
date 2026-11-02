"""Real local startup from prepared argv; this is no Task25 kernel proof."""
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: fixed Python -I -S -B run_pure.py CANDIDATE EVIDENCE LABEL tools.cfd.tests.test_task20_startup
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from tools.cfd import linux_job
from tools.cfd.tests import test_linux_output_binding as output_tests
from tools.cfd.tests import test_task20_maintenance as maintenance_tests

from tools.cfd import contracts, job
from tools.cfd.task20_configuration import parse_configuration, unit_argv
from tools.cfd.task20_preparation import prepare_bundle
from tools.cfd.task20_protocol import Deadline
from tools.cfd.tests.test_job_contract import preserved_root
from tools.cfd.tests import test_task20_preparation as preparation_tests
from tools.cfd.tests.test_task20_runtime import config_fixture


BOOTSTRAP = """import json,runpy,sys
script=sys.argv.pop(1)
sys.argv[0]=script
print(json.dumps({'siteLoaded':'site' in sys.modules,'noSite':sys.flags.no_site}),flush=True)
runpy.run_path(script,run_name='__main__')
"""


class StartupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evidence = preserved_root('startup')
        self.source = Path(__file__).resolve().parents[3]

    def run_entry(self, label: str, command: list[str], script: str, args: list[str]) -> None:
        # Given: flags emitted by the actual runtime launch builder.
        flags = command[1:command.index(script)]
        argv = [sys.executable, *flags, '-c', BOOTSTRAP, script, *args]
        # When: the real entry executes locally with those exact startup flags.
        child = subprocess.run(argv, cwd=self.source, capture_output=True, timeout=10)
        (self.evidence / (label + '.stdout.bin')).write_bytes(child.stdout)
        (self.evidence / (label + '.stderr.bin')).write_bytes(child.stderr)
        (self.evidence / (label + '.receipt.json')).write_bytes(contracts.encoded(
            {'argv': argv, 'requestedCommand': command, 'exit': child.returncode,
             'joined': True, 'kernelEvidence': False, 'runtimeReady': False}))
        # Then: automatic site startup is absent and the real guard refuses.
        startup, diagnostic = child.stdout.splitlines()
        self.assertEqual(child.returncode, 3)
        self.assertEqual(json.loads(startup), {'siteLoaded': False, 'noSite': 1})
        reply = json.loads(diagnostic)
        self.assertTrue(reply.get('code') == 'RuntimeBlocked' or reply.get('status') == 'blocked')

    def test_native_unit_when_no_authority_preserves_no_site_startup(self) -> None:
        binding = {'linuxSourceRoot': str(self.source), 'linuxJobPath': '/frozen/job.json', '_budget': dict(job.MAXIMA)}
        config = parse_configuration(contracts.encoded(config_fixture('9fbfd3e8-1c9a-4ee2-841f-895570132ae0')), binding['_budget'])
        argv = unit_argv(config, binding, 50)
        command = argv[argv.index('--') + 1:]
        self.run_entry('native', command, str(self.source) + '/tools/cfd/linux_job.py', ['limits-probe'])

    def test_bridge_when_building_manager_or_inspection_preserves_no_site_startup(self) -> None:
        system = self.evidence / 'system'
        (system / 'System32').mkdir(parents=True)
        bridge = system / 'System32/wsl.exe'
        bridge.write_bytes(b'inert bridge identity fixture; never executed')
        job_path = self.evidence / 'job.json'
        binding = {'bridgeSha256': contracts.digest(bridge.read_bytes()), 'linuxJobPath': job._linux_path(job_path),
                   'linuxSourceRoot': str(self.source), 'runId': '9fbfd3e8-1c9a-4ee2-841f-895570132ae0', '_remaining_s': 20}
        for action in ('inspect', 'execute'):
            with self.subTest(action=action), patch.dict(os.environ, SystemRoot=str(system)):
                argv = job._bridge_argv(binding, job_path, action)
                command = argv[argv.index('/usr/bin/python3.12'):]
                self.run_entry(action, command, str(self.source) + '/tools/cfd/linux_job.py', ['limits-probe'])

    def test_maintenance_when_preparing_each_phase_preserves_no_site_startup(self) -> None:
        fixture = preparation_tests.PreparationTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        request = self.evidence / 'request.json'
        request.write_bytes(contracts.encoded(fixture.request))
        bundle = self.evidence / 'bundle'
        prepare_bundle(request, bundle)
        document = json.loads((bundle / 'owned-apply-rollback.json').read_bytes())
        for phase, command in document['phaseArgv'].items():
            with self.subTest(phase=phase):
                emitted_script = command[command.index('-B') + 1]
                local_command = [*command[:command.index(emitted_script)], str(self.source / 'tools/cfd/task20_initialization.py'), *command[command.index(emitted_script) + 1:]]
                self.run_entry(phase, local_command, str(self.source / 'tools/cfd/task20_initialization.py'), [phase, '--request', 'relative-rejected.json'])


class CapturedProbe(RuntimeError):
    pass


class AdditionalStartupTests(StartupTests):
    def _inspect_with_files(self, alias: bytes, version: bytes) -> contracts.Record:
        actual = self.evidence / 'python3.12'
        actual.write_bytes(version)
        other = self.evidence / 'python3'
        other.write_bytes(alias)
        manager = self.evidence / 'systemd-run'
        manager.write_bytes(b'fixed manager fixture')
        empty = self.evidence / 'empty'
        empty.mkdir()
        paths = {'/usr/bin/python3': other, '/usr/bin/python3.12': actual, '/usr/bin/systemd-run': manager}
        def scoped_path(text: str) -> Path:
            return paths.get(str(text), Path(text))
        class Storage:
            root = empty
            def __init__(self, session: SimpleNamespace) -> None:
                self.session = session
            def verify(self, *, require_process_limit: bool) -> contracts.Record:
                return {'softwareFixture': True}
        binding = {'pythonSha256': contracts.digest(b'qualified interpreter'), 'managerSha256': contracts.digest(manager.read_bytes()),
                   'programs': {}, 'libraries': [], 'linuxJobPath': str(self.evidence / 'job.json')}
        with patch.dict(sys.modules, resource=SimpleNamespace()), patch.object(linux_job.os, 'getuid', return_value=61234, create=True), \
                patch.object(linux_job, 'landlock_abi', return_value=3), patch.object(linux_job, 'Path', side_effect=scoped_path), \
                patch('tools.cfd.task20_configuration.registered_adapter', return_value={}), \
                patch('tools.cfd.task20_storage.MappedStorage', Storage):
            return linux_job.inspect_configured({}, binding, session=SimpleNamespace())

    def test_interpreter_when_alias_differs_still_verifies_qualified_version(self) -> None:
        # Given / When: only the explicitly launched version has the approved bytes.
        result = self._inspect_with_files(b'unqualified alias', b'qualified interpreter')
        # Then: no alias is used to select the verified executable.
        self.assertEqual(result['status'], 'prepared_for_explicit_manager')

    def test_interpreter_when_version_drifts_rejects_matching_alias(self) -> None:
        # Given / When: the alias matches but the launched version drifted.
        with self.assertRaises(contracts.ContractError):
            self._inspect_with_files(b'qualified interpreter', b'changed interpreter')

    def test_snapshot_when_obtained_from_real_dispatch_preserves_no_site(self) -> None:
        # Given: existing nonprivileged output-binding fixture, real controller code.
        fixture = output_tests.OutputBindingTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        # When: the actual snapshot command is produced by the execution path.
        self.assertEqual(fixture.execute(), 0)
        command = next(event['argv'] for event in fixture.events if event.get('event') == 'snapshot_finished')
        script = command[command.index('snapshot') - 1]
        # Then: those flags boot the real entry without site and refuse authority.
        self.run_entry('snapshot', command, script, ['limits-probe'])

    def test_probe_when_obtained_before_native_launch_preserves_no_site(self) -> None:
        # Given: real preparation/manager code with existing kernel-only fixture.
        probe_root = self.evidence / 'probe-fixture'
        probe_root.mkdir()
        fixture = maintenance_tests.MaintenanceFixture(probe_root)
        commands: list[list[str]] = []
        def capture(argv: list[str], deadline: Deadline) -> None:
            commands.append(argv)
            raise CapturedProbe()
        with fixture.boundaries():
            session = fixture.open()
            session.dispatch('initialize')
            # When: intercept exactly the native launch boundary, after real argv building.
            with patch('tools.cfd.task20_probe.bounded_launcher', side_effect=capture), self.assertRaises(CapturedProbe):
                session.dispatch('probe')
        command = commands[0][commands[0].index('--') + 1:]
        script = command[command.index('probe') - 1]
        # Then: actual probe flags produce no-site startup and the original guard.
        self.run_entry('probe', command, script, ['probe', '--request', 'relative-rejected.json'])
