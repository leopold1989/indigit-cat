"""Fresh native records and precise mutations; software acceptance, not science."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run through tools/three-qa.ps1 -Task 12 with a bound context.
from __future__ import annotations

from dataclasses import asdict, replace
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import unittest

from tools import three_qa as qa
from tools.workbench_service import verification as v
from tests.workbench_service.test_verification import configuration, mutate


class NativeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(os.environ['WB_VERIFICATION_EVIDENCE']) / self._testMethodName
        self.directory.mkdir(parents=True, exist_ok=False)
        self.cli = Path(os.environ['VEHICLE_CLI_BINARY'])
        self.binary = qa.identity(self.cli)
        self.commands = []
        self.paths: dict[str, Path] = {}

    def command(self, arguments: list[str]) -> bytes:
        """Retain raw streams and OS Job accounting for each real invocation."""
        stem = self.directory / f'command-{len(self.commands):02}'
        argv = [str(self.cli), *arguments]
        invocation = [os.environ['WB_VERIFICATION_RTK'], *argv]
        record = dict(argv=argv, invocation=invocation, cwd=str(qa.ROOT), binary=self.binary,
                      timeoutSeconds=30, environmentOverrides={k: os.environ[k] for k in
                      ('PATH', 'PYTHONNOUSERSITE', 'PYTHONDONTWRITEBYTECODE')})
        with stem.with_suffix('.stdout').open('xb') as out, stem.with_suffix('.stderr').open('xb') as err:
            with qa.OwnedJob() as job:
                with subprocess.Popen(invocation, cwd=qa.ROOT, stdout=out, stderr=err,
                        creationflags=subprocess.CREATE_NO_WINDOW | 0x4) as child:
                    record['pid'] = child.pid
                    job.attach(child)
                    try:
                        record['exitCode'] = child.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        job.stop()
                        record['exitCode'] = child.wait(timeout=5)
                        record['timedOut'] = True
                    record['unexpectedDescendants'] = job.settle()
                    if record['unexpectedDescendants']:
                        job.stop()
                    record['ownedJobActiveAfterCleanup'] = job.active()
        record.update(stdout=qa.identity(stem.with_suffix('.stdout')), stderr=qa.identity(stem.with_suffix('.stderr')))
        qa.write_json(stem.with_suffix('.json'), record)
        self.commands.append(record)
        self.assertEqual(record['exitCode'], 0, record)
        self.assertFalse(record.get('timedOut', False))
        self.assertEqual(record['unexpectedDescendants'], 0)
        self.assertEqual(record['ownedJobActiveAfterCleanup'], 0)
        return stem.with_suffix('.stdout').read_bytes()

    def report(self, name: str, record: v.NativeRecord) -> dict[str, v.Check]:
        qa.write_json(self.directory / (name + '-input.json'), asdict(record))
        report = v.verify(record)
        qa.write_json(self.directory / (name + '-report.json'), asdict(report))
        return {check.check_id: check for check in report.checks}

    def run_native(self, name: str, c: v.Configuration, dynamic: Path | None = None) -> v.NativeRecord:
        """Port the retained manual surface's actual CLI and manifest adapter."""
        path = self.directory / (name + '.csv')
        if dynamic is not None:
            qa.write_json(self.directory / (name + '-dynamic-source.json'), qa.identity(dynamic))
            args = ['--model', 'dynamic', '--dynamic-config', str(dynamic)]
        else:
            args = ['--model', c.model, '--powertrain', c.powertrain, '--mass-kg', c.mass_kg,
                '--wheel-radius-m', c.radius_m, '--initial-speed', c.initial_speed_m_s,
                '--duration', c.duration_s, '--step-s', c.step_s, '--drag-area-m2', c.drag_area_m2,
                '--rolling-coefficient', c.rolling, '--friction-coefficient', c.friction,
                '--wind', c.wind_m_s, '--road-grade', c.grade, '--throttle', c.throttle, '--brake', c.brake]
            match c.model:
                case v.Model.LEGACY:
                    args += ['--air-density-kg-m3', c.density_kg_m3]
                case v.Model.EXTENDED:
                    args += ['--roof-drag-area-m2', 0, '--ambient-k', 293.15, '--accessory', 0]
                case v.Model.DYNAMIC:
                    self.fail('dynamic requires its actual frozen configuration file')
        self.command([str(x) for x in [*args, '--output', path]])
        manifest_path = Path(str(path) + '.manifest.json')
        manifest = json.loads(manifest_path.read_bytes())
        if c.model == v.Model.EXTENDED:
            options = dict(manifest['options'])
            c = replace(c, mass_kg=float(options['--mass-kg']) + float(options['--payload']),
                wheel_inertia_kg_m2=float(options['--wheel-inertia-kg-m2']),
                tire_capacity_j_k=float(options['--tire-heat-capacity-j-k']),
                engine_capacity_j_k=float(options['--engine-heat-capacity-j-k']),
                front_fraction=float(options['--front-drive-torque-fraction']),
                gear_ratios=(9.,) if c.powertrain == v.Powertrain.ELECTRIC else
                    tuple(float(options['--gear-ratio-' + str(i)]) for i in range(1, 9)),
                final_drive=1. if c.powertrain == v.Powertrain.ELECTRIC else float(options['--final-drive-ratio']))
        qa.write_json(self.directory / (name + '-bindings.json'), dict(binary=self.binary,
            csv=qa.identity(path), manifest=qa.identity(manifest_path), configuration=asdict(c)))
        record = v.read_native(path, c, self.binary['sha256'])
        self.paths[record.artifact_sha256] = path
        checks = self.report(name, record)
        self.assertEqual([key for key, check in checks.items() if check.status == 'failed'], [])
        self.assertGreater(len(record.samples), 1)
        return record

    def mutation(self, name: str, r: v.NativeRecord, changes: dict[str, float]) -> v.NativeRecord:
        """Change sample 1 on disk and renew only CSV hash/bytes in its manifest."""
        source = self.paths[r.artifact_sha256]
        lines = source.read_text(encoding='utf-8').splitlines()
        comments = [line for line in lines if line.startswith('#')]
        reader = csv.DictReader(line for line in lines if not line.startswith('#'))
        rows = list(reader)
        for key, value in changes.items():
            column = 'generation' if key == 'fuel_generation' else key
            self.assertIn(column, reader.fieldnames)
            rows[1][column] = str(value)
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=reader.fieldnames, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        target = self.directory / (name + '.csv')
        target.write_text('\n'.join(comments) + '\n' + stream.getvalue(), encoding='utf-8', newline='')
        manifest = json.loads(Path(str(source) + '.manifest.json').read_bytes())
        binding = qa.identity(target)
        qa.write_json(Path(str(target) + '.manifest.json'), dict(manifest,
            csv_sha256=binding['sha256'], csv_bytes=binding['bytes']))
        return v.read_native(target, r.configuration, self.binary['sha256'])

    def dynamic(self, short: str) -> v.NativeRecord:
        path = qa.ROOT / ('tests/data/dynamic-' + short + '.json')
        d = json.loads(path.read_bytes())
        b = d['chassis']['base']
        c = v.Configuration(v.Model.DYNAMIC, v.Powertrain.COMBUSTION, b['massKg'], b['wheelRadiusM'],
            d['initial']['speedMps'], b['durationS'], b['stepS'],
            101325 / (287.05 * d['chassis']['ambientTemperatureK']), b['dragAreaM2'], b['windMps'],
            0., b['throttle'], b['brake'], b['rollingCoefficient'], b['frictionCoefficient'],
            wheel_inertia_kg_m2=d['chassis']['wheelInertiaKgM2'],
            tire_capacity_j_k=d['chassis']['tireHeatCapacityJPerK'], dynamic_mode=d['mode'])
        return self.run_native(short, c, path)

    def triple(self) -> list[v.NativeRecord]:
        return [self.run_native('grid-' + str(i), configuration(duration_s=1.013, step_s=h,
                    drag_area_m2=.65, rolling=.012)) for i, h in enumerate((.004, .002, .001))]

    def test_legacy_when_constant_force_and_closed_10s(self) -> None:
        # Given frozen analytic domains; when the real CLI exports; then gates pass.
        r = self.run_native('L1', configuration())
        self.assertEqual(self.report('L1-checked', r)['analytic.motion'].status, 'pass')
        for power in v.Powertrain:
            r = self.run_native('L0-' + power, configuration(powertrain=power,
                initial_speed_m_s=12., duration_s=10., throttle=0.))
            self.assertEqual(self.report('L0-' + power + '-checked', r)['energy.closed10'].status, 'pass')
        self.command(['--replay', str(self.directory / 'L1.csv.manifest.json')])
        qa.write_json(self.directory / 'replay-scope.json', dict(purpose='reproducibility_only', scientificStatus='unvalidated'))

    def test_convergence_when_real_h_h2_h4(self) -> None:
        # Given actual matched grids; when independently compared; then frozen gate passes.
        result = v.convergence(self.triple())
        qa.write_json(self.directory / 'convergence.json', asdict(result))
        self.assertEqual(result.status, 'pass', result.reason)
        self.assertEqual(len(result.residuals), 4)

    def test_extended_when_actual_axle_speeds(self) -> None:
        # Given both powertrains; when the real extended CLI runs; then axle identities pass.
        for power, throttle, duration in ((v.Powertrain.ELECTRIC, .2, 1.), (v.Powertrain.COMBUSTION, .4, .2)):
            r = self.run_native(power, configuration(model=v.Model.EXTENDED, powertrain=power,
                initial_speed_m_s=8., duration_s=duration, throttle=throttle, drag_area_m2=.65,
                rolling=.012, density_kg_m3=101325 / (287.05 * 293.15)))
            self.assertEqual(self.report(power + '-checked', r)['axle.identity'].status, 'pass')

    def test_dynamic_when_accepted_grid_ports_inventory(self) -> None:
        # Given fired and overrun configs; when native exports; then observable identities pass.
        for short in ('d1', 'd2'):
            checks = self.report(short + '-checked', self.dynamic(short))
            for key in ('accepted.grid', 'dynamic.ports', 'dynamic.inventory', 'axle.identity'):
                self.assertEqual(checks[key].status, 'pass', checks[key].reason)
            self.assertEqual(checks['dynamic.trial_atomicity'].status, 'unvalidated')
            self.assertTrue(checks['dynamic.trial_atomicity'].reason)

    def test_reject_when_torque_metadata_and_force_mutated(self) -> None:
        # Given a fresh extended record; when units/frame/force change; then reject.
        r = self.run_native('extended', configuration(model=v.Model.EXTENDED, initial_speed_m_s=8.,
            duration_s=1., throttle=.2, drag_area_m2=.65, rolling=.012,
            density_kg_m3=101325 / (287.05 * 293.15)))
        for field, value in (('unit', 'N'), ('frame', 'world_Z_up')):
            specs = dict(r.quantities)
            specs['rear_drive_Nm'] = replace(specs['rear_drive_Nm'], **{field: value})
            self.assertEqual(self.report(field, replace(r, quantities=specs))['axle.identity'].status, 'failed')
        wrong = self.mutation('duplicate-force', r, dict(contact_x_N=2 * r.samples[1].values['contact_x_N']))
        self.assertEqual(self.report('duplicate-force', wrong)['axle.identity'].status, 'failed')

    def test_reject_when_dynamic_front_rear_generation_and_fuel_mutated(self) -> None:
        # Given fresh fired/overrun data; when precise corrected boundaries change; then reject.
        for short in ('d1', 'd2'):
            r = self.dynamic(short)
            for key in ('front_drive_Nm', 'front_engine_brake_Nm', 'front_transmission_Nm'):
                for value in (7., -7., 1e-12):
                    name = f'{short}-{key}-{value}'
                    self.assertEqual(self.report(name, self.mutation(name, r, {key: value}))['dynamic.ports'].status, 'failed')
            s = r.samples[1].values
            power = s['rear_port_W'] + 100.
            wrong = self.mutation(short + '-rear-port', r, dict(rear_port_W=power,
                rear_port_Nm=power / s['rear_port_rad_s'], transmission_loss_W=s['shaft_W'] - power))
            checks = self.report(short + '-coherent-rear-port', wrong)
            self.assertEqual(checks['dynamic.ports'].status, 'pass')
            self.assertEqual(checks['axle.identity'].status, 'failed')
            for name, changes, key in (
                ('duplicate-generation', {'fuel_generation': 0.}, 'accepted.grid'),
                ('fuel-recommit', {'consumed_fuel_kg': s['consumed_fuel_kg'] + .001}, 'dynamic.inventory')):
                self.assertEqual(self.report(short + '-' + name, self.mutation(short + '-' + name, r, changes))[key].status, 'failed')
            path = self.directory / (short + '.csv')
            manifest = json.loads(Path(str(path) + '.manifest.json').read_bytes())
            for model in ('legacy', 'extended', None, True):
                changed = self.directory / f'{short}-model-{model}.csv'
                changed.write_bytes(path.read_bytes())
                qa.write_json(Path(str(changed) + '.manifest.json'), dict(manifest, model=model))
                with self.assertRaises(v.InputError) as caught:
                    v.read_native(changed, r.configuration, self.binary['sha256'])
                self.assertEqual(caught.exception.code, 'native_identity')

    def test_reject_when_real_refinement_is_nonmonotone(self) -> None:
        # Given a passing real triple; when middle terminal position reverses; then unvalidated.
        records = self.triple()
        control = v.convergence(records)
        qa.write_json(self.directory / 'control-convergence.json', asdict(control))
        self.assertEqual(control.status, 'pass')
        records[1] = mutate(records[1], len(records[1].samples) - 1,
            position_x_m=records[0].samples[-1].values['position_x_m'] - .01)
        qa.write_json(self.directory / 'nonmonotone-input.json', [asdict(r) for r in records])
        result = v.convergence(records)
        qa.write_json(self.directory / 'nonmonotone.json', asdict(result))
        self.assertEqual(result.status, 'unvalidated')
