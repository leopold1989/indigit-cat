"""Independent analytic inputs and concrete mutations; no native-data fixtures.

These unit fixtures are software tests, not manufacturer or solver validation.
Fresh native CSV/manifest/manual proof is recorded separately by task 12.
"""
# noqa: SIZE_OK — assigned test file owns all checker fixtures and negative cases.
from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

from tools.workbench_service import verification as v
from workbench.tests.test_reference import constant_force_envelope, payload_of, ref as old_reference, wrap

ROOT = Path(__file__).resolve().parents[2]


def configuration(**changes) -> v.Configuration:
    """Explicit assumed L1 fixture frozen by DES-022 8.3, no manufacturer data."""
    return replace(v.Configuration(v.Model.LEGACY, v.Powertrain.ELECTRIC,
        1600., .32, 1., 2., .002, 1.225, 0., 0., 0., .65, 0., 0., .9), **changes)


def record(c: v.Configuration | None = None) -> v.NativeRecord:
    """Closed-form L0/L1/G0 record; independent of the checker's calculations."""
    c = c or configuration()
    a = 2.970703125 if c.throttle else -9.80665 * c.grade / math.sqrt(1 + c.grade ** 2)
    rows = []
    for i in range(math.ceil(c.duration_s / c.step_s) + 1):
        t = min(i * c.step_s, c.duration_s)
        speed = c.initial_speed_m_s + a * t
        x = c.initial_speed_m_s * t + a * t * t / 2
        force = 4753.125 if c.throttle else 0.
        values = dict(time_s=t, position_x_m=x, speed_x_m_s=speed, acceleration_x_m_s2=a,
            normal_z_N=1600 * 9.80665 / math.sqrt(1 + c.grade ** 2), gravity_z_N=-15690.64,
            drive_x_N=force, brake_x_N=0., aero_x_N=0., rolling_x_N=0., shaft_Nm=force * .32 / 9,
            shaft_rad_s=speed * 9 / .32, wheel_angle_rad=x / .32, mechanical_W=force * speed,
            kinetic_J=800 * speed * speed, work_J=force * x, dissipated_J=0., energy_residual_J=0.)
        if c.grade:
            values.update(domain_reaction_N=0., potential_J=15690.64 * c.grade / math.sqrt(1 + c.grade ** 2) * x)
        rows.append(v.Sample(values))
    version = 'assumed-1d-grade-v0.1' if c.grade else 'assumed-1d-v0.1'
    return v.NativeRecord(c, version, tuple(rows), {k: v.quantity(k, c) for k in rows[0].values}, 'a' * 64, 'b' * 64)


def mutate(r: v.NativeRecord, index: int, **changes: float | None) -> v.NativeRecord:
    rows = list(r.samples)
    rows[index] = v.Sample(dict(rows[index].values, **changes))
    return replace(r, samples=tuple(rows))


def checks(r: v.NativeRecord) -> dict[str, v.Check]:
    return {c.check_id: c for c in v.verify(r).checks}


def axle_record(model: v.Model = v.Model.EXTENDED) -> v.NativeRecord:
    """A stationary two-snapshot algebra fixture with unequal axle speeds."""
    c = configuration(model=model, powertrain=v.Powertrain.COMBUSTION, duration_s=.002,
        wheel_inertia_kg_m2=2.4, tire_capacity_j_k=18000., engine_capacity_j_k=120000.,
        front_fraction=.35, gear_ratios=(4.,), final_drive=2.)
    values = dict(time_s=0., position_x_m=0., speed_x_m_s=1., acceleration_x_m_s2=.1875,
        normal_z_N=15690.64, gravity_z_N=-15690.64, contact_x_N=300., aero_x_N=0.,
        domain_reaction_N=0., front_force_x_N=100., rear_force_x_N=200., front_normal_z_N=7000., rear_normal_z_N=8690.64,
        front_wheel_rad_s=4., rear_wheel_rad_s=5., front_slip_velocity_m_s=.28, rear_slip_velocity_m_s=.60,
        front_slip_W=28., rear_slip_W=120., front_drive_Nm=7., rear_drive_Nm=13.,
        front_engine_brake_Nm=0., rear_engine_brake_Nm=0., wheel_source_W=93.,
        shaft_rad_s=37.2, shaft_Nm=2.5, body_kinetic_J=800., wheel_kinetic_J=49.2,
        source_work_J=0., aero_work_J=0., slip_J=0., brake_J=0., rolling_J=0., engine_brake_J=0.,
        mechanical_residual_J=0., front_tire_K=300., rear_tire_K=301., engine_K=340.,
        tire_heat_J=0., tire_cooling_J=0., engine_heat_J=0., engine_cooling_J=0., thermal_residual_J=0., gear=1.)
    if model == v.Model.DYNAMIC:
        values.update(front_drive_Nm=0., rear_port_W=65., shaft_W=100., rear_port_Nm=13., rear_port_rad_s=5.,
            engine_W=105., accessory_W=5., transmission_loss_W=35., front_transmission_Nm=0.,
            initial_fuel_kg=1., remaining_fuel_kg=1., consumed_fuel_kg=0., fuel_rate_kg_s=.001,
            engine_work_J=0., shaft_work_J=0., accessory_J=0., rear_net_work_J=0., transmission_loss_J=0.,
            tire_thermal_residual_J=0., friction_brake_J=0., interval_begin_s=0., interval_end_s=0., fuel_generation=0.)
        values['shaft_Nm'] = 100 / 37.2
    second = dict(values, time_s=.002)
    if model == v.Model.DYNAMIC:
        second.update(fuel_generation=1., interval_begin_s=0., interval_end_s=.002)
    version = 'assumed-fixed-split-slip-thermal-v0.8' if model == v.Model.EXTENDED else 'exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.5'
    return v.NativeRecord(c, version, (v.Sample(values), v.Sample(second)),
        {k: v.quantity(k, c) for k in values}, 'a' * 64, 'b' * 64)


def trial(accepted: bool = True) -> v.Trial:
    # A linear-in-stage-time rate: integral on [0,.002] is known independently.
    rates = dict(consumed_fuel_kg=.001, accessory_J=5., transmission_loss_J=7.,
        shaft_work_J=100., engine_work_J=105., rear_net_work_J=93.)
    before = {k: 0. for k in rates}
    after = {k: val * .002 if accepted else 0. for k, val in rates.items()}
    return v.Trial(accepted, .002, 0, int(accepted), before, after, tuple(dict(rates) for _ in range(7)), 0., .002)


class HappyTests(unittest.TestCase):
    def test_constant_force_known_solution_when_unsaturated(self):
        # Given frozen L1; when all samples checked; then analytic and SI gates pass.
        result = checks(record())
        for key in ('mechanics.identity', 'analytic.motion', 'energy.balance', 'aero.direction'):
            self.assertEqual(result[key].status, 'pass', result[key].reason)
        self.assertAlmostEqual(record().samples[-1].values['speed_x_m_s'], 6.94140625)
        self.assertAlmostEqual(record().samples[-1].values['position_x_m'], 7.94140625)

    def test_closed_10s_when_both_powertrains_coast(self):
        for power in (v.Powertrain.ELECTRIC, v.Powertrain.COMBUSTION):
            c = configuration(powertrain=power, initial_speed_m_s=12., duration_s=10., throttle=0.)
            result = checks(record(c))
            self.assertEqual(result['energy.closed10'].status, 'pass')
            self.assertEqual(result['analytic.motion'].status, 'pass')
            self.assertEqual(result['thermal.identity'].status, 'not_applicable')

    def test_grade_solution_when_downhill_from_rest(self):
        result = checks(record(configuration(grade=-.1, initial_speed_m_s=0., throttle=0.)))
        self.assertEqual(result['analytic.motion'].status, 'pass')
        self.assertEqual(result['energy.balance'].status, 'pass')

    def test_axle_power_when_unequal_speeds_and_weighted_shaft(self):
        result = checks(axle_record())
        self.assertEqual(result['axle.identity'].status, 'pass', result['axle.identity'])
        self.assertEqual(result['thermal.identity'].status, 'pass')
        self.assertEqual(result['dynamic.inventory'].status, 'not_applicable')

    def test_dynamic_ports_inventory_when_actual_net_axle_power(self):
        result = checks(axle_record(v.Model.DYNAMIC))
        for key in ('axle.identity', 'dynamic.ports', 'dynamic.inventory', 'thermal.identity'):
            self.assertEqual(result[key].status, 'pass', result[key])
        self.assertEqual(result['dynamic.trial_atomicity'].status, 'unvalidated')

    def test_trial_quadrature_when_accepted_and_rejected(self):
        accepted = trial()
        rejected = replace(trial(False), generation_before=1, generation_after=1,
            before=accepted.after, after=accepted.after, begin_s=.002, end_s=.004)
        result = v.check_trials((accepted, rejected), axle_record(v.Model.DYNAMIC).configuration)
        self.assertEqual(result.status, 'pass', result)
        self.assertEqual(len(result.residuals), 12)

    def test_trial_quadrature_when_stage_rate_is_linear(self):
        original = trial()
        times = (0., 1/5, 3/10, 4/5, 8/9, 1., 1.)
        stages = tuple({k: value + t for k, value in original.stage_rates[0].items()} for t in times)
        after = {k: .002 * (value + .5) for k, value in original.stage_rates[0].items()}
        result = v.check_trials((replace(original, stage_rates=stages, after=after),), axle_record(v.Model.DYNAMIC).configuration)
        self.assertEqual(result.status, 'pass', result)

    def test_replay_when_same_records_is_reproducibility_only(self):
        result = v.compare_replay(record(), record())
        self.assertEqual(result.status, 'pass')
        self.assertEqual(result.purpose, 'reproducibility_only')
        self.assertEqual(v.verify(record()).scientific_status, 'unvalidated')

    def test_convergence_when_smooth_monotone_terminal_outputs(self):
        # Given analytical O(h^2) perturbations, not a native solver accuracy claim.
        base = configuration(duration_s=.02, step_s=.004)
        records = []
        for h in (.004, .002, .001):
            r = record(replace(base, step_s=h))
            last = r.samples[-1]
            records.append(mutate(r, len(r.samples) - 1,
                **{key: last.values[key] + h * h for key in ('position_x_m', 'speed_x_m_s', 'work_J', 'dissipated_J')}))
        # When the independent three-grid method runs, then every selected output passes.
        result = v.convergence(records)
        self.assertEqual(result.status, 'pass', result)
        self.assertEqual(len(result.residuals), 4)

    def test_native_csv_when_hash_header_and_frozen_identity_match(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'record.csv'
            raw = b'# schema=longitudinal-demo-1; model=assumed-1d-v0.1; validation=unvalidated\ntime_s,speed_x_m_s\n0,1\n'
            path.write_bytes(raw)
            manifest = dict(csv_sha256=hashlib.sha256(raw).hexdigest(), csv_bytes=len(raw),
                model='legacy', model_version='assumed-1d-v0.1', csv_schema='longitudinal-demo-1', manifest_schema='vehicle-experiment-manifest-1', integrator='implicit-midpoint')
            Path(str(path) + '.manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            parsed = v.read_native(path, configuration(), 'a' * 64)
            self.assertEqual(parsed.samples[0].values, {'time_s': 0., 'speed_x_m_s': 1.})
            self.assertEqual(parsed.artifact_sha256, hashlib.sha256(raw).hexdigest())


class FailureTests(unittest.TestCase):
    def test_configuration_when_boolean_or_nonfinite_parameter(self):
        for bad in (True, math.nan, math.inf, -1.):
            with self.subTest(value=bad), self.assertRaises(v.InputError):
                configuration(mass_kg=bad)

    def test_native_csv_when_stale_hash_mixed_schema_or_duplicate_header(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'record.csv'
            original = b'# schema=longitudinal-demo-1; model=assumed-1d-v0.1; validation=unvalidated\ntime_s,speed_x_m_s\n0,1\n'
            for name in ('stale-hash', 'mixed-schema', 'duplicate-header', 'wrong-byte-count', 'wrong-csv-identity'):
                with self.subTest(name=name):
                    raw = original.replace(b'time_s,speed_x_m_s', b'time_s,time_s') if name == 'duplicate-header' else original
                    if name == 'wrong-csv-identity':
                        raw = original.replace(b'longitudinal-demo-1', b'generic-record-1')
                    path.write_bytes(raw)
                    manifest = dict(csv_sha256='0' * 64 if name == 'stale-hash' else hashlib.sha256(raw).hexdigest(),
                        csv_bytes=len(raw) + int(name == 'wrong-byte-count'), model='legacy', model_version='assumed-1d-v0.1',
                        csv_schema='generic-record-1' if name == 'mixed-schema' else 'longitudinal-demo-1',
                        manifest_schema='vehicle-experiment-manifest-1', integrator='implicit-midpoint')
                    Path(str(path) + '.manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
                    with self.assertRaises(v.InputError):
                        v.read_native(path, configuration(), 'a' * 64)

    def test_native_model_when_manifest_missing_mixed_boolean_or_unknown(self):
        # Given each catalog identity with valid bytes; when only model changes;
        # then rejection is native identity, before CSV parsing can mask the bug.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'record.csv'
            for contract in v.CATALOG['nativeContracts']:
                model = v.Model(contract['model'])
                c = configuration(model=model, powertrain=v.Powertrain.COMBUSTION,
                    grade=.1 if contract['grade'] else 0., mapped_aero=contract['mapped'])
                manifest = dict(model=contract['model'], model_version=contract['modelVersion'],
                    csv_schema=contract['csvSchema'], manifest_schema=contract['manifestSchema'],
                    integrator=contract['integrator'], csv_rows=1)
                header = '# descriptor=' + json.dumps(manifest) if model == v.Model.DYNAMIC else (
                    f"# schema={manifest['csv_schema']}; model={manifest['model_version']}; validation=unvalidated")
                raw = (header + '\ntime_s,speed_x_m_s\n0,1\n').encode()
                path.write_bytes(raw)
                manifest.update(csv_sha256=hashlib.sha256(raw).hexdigest(), csv_bytes=len(raw))
                manifest_path = Path(str(path) + '.manifest.json')
                manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
                self.assertEqual(v.read_native(path, c, 'a' * 64).model_version, contract['modelVersion'])
                for bad in ('missing', None, True, False, 0, 1, '', 'unknown',
                            *(m.value for m in v.Model if m != model)):
                    with self.subTest(version=contract['modelVersion'], model=bad):
                        wrong = dict(manifest, model=bad)
                        if bad == 'missing':
                            del wrong['model']
                        manifest_path.write_text(json.dumps(wrong), encoding='utf-8')
                        with self.assertRaises(v.InputError) as caught:
                            v.read_native(path, c, 'a' * 64)
                        self.assertEqual(caught.exception.code, 'native_identity')

    def test_dynamic_ports_when_front_torque_is_nonzero(self):
        # Given a valid rear-only fixture; when front torque alone is injected;
        # then even an arbitrarily small nonzero front drive is rejected.
        r = axle_record(v.Model.DYNAMIC)
        for key in ('front_drive_Nm', 'front_engine_brake_Nm', 'front_transmission_Nm'):
            for bad in (7., -7., 1e-12):
                with self.subTest(quantity=key, value=bad):
                    result = checks(mutate(r, 1, **{key: bad}))['dynamic.ports']
                    self.assertEqual(result.status, 'failed')

    def test_dynamic_rear_power_when_both_axle_sum_is_coherent(self):
        # Given 13 Nm * 5 rad/s = 65 W rear power; when front power is hidden
        # in a coherent 93 W port; then the source rear-only identity rejects it.
        wrong = mutate(axle_record(v.Model.DYNAMIC), 1, front_drive_Nm=7.,
            rear_port_W=93., rear_port_Nm=18.6, transmission_loss_W=7.)
        self.assertEqual(checks(wrong)['axle.identity'].status, 'failed')

    def test_wrong_dimension_frame_and_point_when_torque_metadata_mutated(self):
        r = axle_record()
        for field, wrong in (('unit', 'N'), ('frame', 'world_Z_up'), ('point', 'lumped CG')):
            with self.subTest(field=field):
                specs = dict(r.quantities)
                specs['rear_drive_Nm'] = replace(specs['rear_drive_Nm'], **{field: wrong})
                result = checks(replace(r, quantities=specs))
                self.assertEqual(result['axle.identity'].status, 'failed')

    def test_duplicate_force_when_contact_is_applied_twice(self):
        result = checks(mutate(axle_record(), 1, contact_x_N=600.))
        self.assertEqual(result['axle.identity'].status, 'failed')

    def test_wrong_aero_sign_when_tailwind_force_flipped(self):
        r = record(configuration(wind_m_s=20., drag_area_m2=.65))
        # At v=1, tailwind must give +143.723125 N, not negative ground drag.
        r = mutate(r, 0, aero_x_N=-143.723125)
        self.assertEqual(checks(r)['aero.direction'].status, 'failed')

    def test_wrong_axle_source_when_legacy_no_slip_power_substituted(self):
        result = checks(mutate(axle_record(), 1, wheel_source_W=300.))
        self.assertEqual(result['axle.identity'].status, 'failed')

    def test_wrong_energy_and_heat_when_recorded_residual_hidden(self):
        for key, value, check in (('work_J', 0., 'energy.balance'), ('energy_residual_J', 10., 'energy.balance')):
            self.assertEqual(checks(mutate(record(), 50, **{key: value}))[check].status, 'failed')
        self.assertEqual(checks(mutate(axle_record(), 1, tire_heat_J=25.))['thermal.identity'].status, 'failed')

    def test_duplicate_time_and_generation_when_accepted_step_repeated(self):
        r = axle_record(v.Model.DYNAMIC)
        for changes in ({'time_s': 0.}, {'fuel_generation': 0.}, {'interval_begin_s': .001}):
            self.assertEqual(checks(mutate(r, 1, **changes))['accepted.grid'].status, 'failed')

    def test_fuel_recommit_when_inventory_and_trial_mutated(self):
        r = mutate(axle_record(v.Model.DYNAMIC), 1, consumed_fuel_kg=.001)
        self.assertEqual(checks(r)['dynamic.inventory'].status, 'failed')
        t = trial()
        wrong = replace(t, after=dict(t.after, consumed_fuel_kg=t.after['consumed_fuel_kg'] * 2))
        self.assertEqual(v.check_trials((wrong,), r.configuration).status, 'failed')
        self.assertEqual(v.check_trials((t, t), r.configuration).status, 'failed')
        duplicated_interval = replace(t, before=t.after,
            after={k: val * 2 for k, val in t.after.items()}, generation_before=1, generation_after=2)
        self.assertEqual(v.check_trials((t, duplicated_interval), r.configuration).status, 'failed')

    def test_rejected_trial_when_any_energy_side_effect_committed(self):
        t = trial(False)
        for key in t.after:
            with self.subTest(key=key):
                wrong = replace(t, after=dict(t.after, **{key: 1e-12}))
                self.assertEqual(v.check_trials((wrong,), axle_record(v.Model.DYNAMIC).configuration).status, 'failed')

    def test_missing_source_when_unavailable_is_never_zero(self):
        r = mutate(axle_record(v.Model.DYNAMIC), 1, rear_port_W=None)
        self.assertEqual(checks(r)['dynamic.ports'].status, 'unvalidated')
        self.assertEqual(v.check_trials((), r.configuration).status, 'unvalidated')

    def test_bad_number_when_bool_nan_and_infinity(self):
        for bad in (True, math.nan, math.inf):
            result = checks(mutate(record(), 1, speed_x_m_s=bad))
            self.assertEqual(result['accepted.grid'].status, 'pass')
            self.assertEqual(result['mechanics.identity'].status, 'failed')

    def test_wrong_native_version_when_generic_identity_substituted(self):
        result = checks(replace(record(), model_version='generic-awd-1.0.0'))
        self.assertEqual(result['identity'].status, 'failed')

    def test_native_package_when_submitted_to_unchanged_generic_verifier(self):
        # Given an accepted analytic generic envelope; when only its model
        # identity changes and its canonical hash is renewed; reject at identity.
        control = constant_force_envelope()
        self.assertEqual(old_reference.inspect_envelope(control)['status'], 'accepted')
        for contract in v.CATALOG['nativeContracts']:
            with self.subTest(version=contract['modelVersion']):
                payload = payload_of(control)
                payload['model'] = contract['modelVersion']
                verdict = old_reference.inspect_envelope(wrap(payload))
                self.assertEqual(verdict['status'], 'rejected')
                self.assertEqual(verdict['checks'][0]['code'], 'envelope')
                self.assertTrue(verdict['checks'][0]['passed'])
                self.assertEqual(verdict['checks'][-1]['code'], 'identity')
                self.assertFalse(verdict['checks'][-1]['passed'])

    def test_nonmonotone_and_roundoff_when_refinement_looks_small(self):
        base = configuration(duration_s=.02, step_s=.004)
        records = [record(replace(base, step_s=h)) for h in (.004, .002, .001)]
        for values in ((1., 1.001, 1.0005), (1., 1., 1.), (1., 1.001, 1.003)):
            changed = [mutate(r, len(r.samples) - 1, position_x_m=x) for r, x in zip(records, values)]
            self.assertEqual(v.convergence(changed).status, 'unvalidated')

    def test_convergence_when_identity_event_or_grid_differs(self):
        base = configuration(duration_s=.02, step_s=.004)
        records = [record(replace(base, step_s=h)) for h in (.004, .002, .001)]
        records[1] = replace(records[1], binary_sha256='c' * 64)
        self.assertEqual(v.convergence(records).status, 'failed')
        records[1] = replace(records[0], configuration=replace(base, step_s=.002), events=('shift',))
        self.assertEqual(v.convergence(records).status, 'unvalidated')
        self.assertEqual(v.convergence((axle_record(v.Model.DYNAMIC),) * 3).status, 'not_applicable')

    def test_replay_when_mutated_position_or_exact_time(self):
        original = record()
        for key in ('position_x_m', 'time_s'):
            wrong = mutate(original, 20, **{key: original.samples[20].values[key] + .1})
            self.assertEqual(v.compare_replay(original, wrong).status, 'failed')


if __name__ == '__main__':
    unittest.main()
