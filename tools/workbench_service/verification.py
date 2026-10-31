"""Independent SI identities, not a solver or a scientific approval authority.

Frozen methods/scales: DES-022 §8.2 and PRD §7.1. Native replay is deliberately
separate. A storage adapter must supply the frozen configuration and binary hash.
CSV cannot establish rejected-trial atomicity; that requires actual stage audits.
"""
# noqa: SIZE_OK — the assignment permits one numerical-checker product module only.
from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
import hashlib
import io
import json
import math
from pathlib import Path
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Final, Literal, assert_never

CATALOG_PATH: Final = Path(__file__).resolve().parents[2] / 'workbench/contracts/physics-catalog-v1.json'
CATALOG: Final = json.loads(CATALOG_PATH.read_bytes())
MATH_GATE: Final = 1e-10
ANALYTIC_GATE: Final = .001
CONVERGENCE_GATE: Final = .01
G: Final = 9.80665
DP5: Final = (35 / 384, 0., 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84, 0.)
IdentityCheck = Literal['aero.direction', 'mechanics.identity', 'axle.identity', 'dynamic.ports',
                        'dynamic.inventory', 'energy.balance', 'thermal.identity']


class Model(StrEnum):
    LEGACY = 'legacy'
    EXTENDED = 'extended'
    DYNAMIC = 'dynamic'


class Powertrain(StrEnum):
    ELECTRIC = 'electric'
    COMBUSTION = 'combustion'


@dataclass(frozen=True, slots=True)
class InputError(ValueError):
    code: str
    detail: str


@dataclass(frozen=True, slots=True)
class MissingQuantity(ValueError):
    quantity: str
    reason: str


@dataclass(frozen=True, slots=True)
class Configuration:
    model: Model
    powertrain: Powertrain
    mass_kg: float
    radius_m: float
    initial_speed_m_s: float
    duration_s: float
    step_s: float
    density_kg_m3: float
    drag_area_m2: float
    wind_m_s: float
    grade: float
    throttle: float
    brake: float
    rolling: float
    friction: float
    wheel_inertia_kg_m2: float | None = None
    tire_capacity_j_k: float | None = None
    engine_capacity_j_k: float | None = None
    front_fraction: float | None = None
    gear_ratios: tuple[float, ...] = ()
    final_drive: float | None = None
    dynamic_mode: str | None = None
    longitudinal: bool = True
    mapped_aero: bool = False

    def __post_init__(self) -> None:
        required = (self.mass_kg, self.radius_m, self.initial_speed_m_s, self.duration_s, self.step_s,
                    self.density_kg_m3, self.drag_area_m2, self.wind_m_s, self.grade, self.throttle,
                    self.brake, self.rolling, self.friction)
        if any(type(value) not in (int, float) for value in required):
            raise InputError('configuration', 'finite SI numeric configuration required, not bool')
        numeric = [v for v in asdict(self).values() if type(v) in (int, float)]
        if not all(math.isfinite(v) for v in numeric):
            raise InputError('configuration', 'nonfinite configuration')
        if min(self.mass_kg, self.radius_m, self.duration_s, self.step_s, self.density_kg_m3, self.friction) <= 0:
            raise InputError('configuration', 'positive mass/radius/time/density/friction required')
        if not (.0005 <= self.step_s <= .01 and self.step_s <= self.duration_s <= 600):
            raise InputError('configuration', 'outside declared verification grid/horizon')
        if not (-.30 <= self.grade <= .30 and 0 <= self.throttle <= 1 and 0 <= self.brake <= 1):
            raise InputError('configuration', 'outside grade/control domain')
        if min(self.initial_speed_m_s, self.drag_area_m2, self.rolling) < 0:
            raise InputError('configuration', 'negative forward speed/drag/rolling')
        if any(v is not None and (type(v) not in (int, float) or not math.isfinite(v) or v <= 0)
               for v in (self.wheel_inertia_kg_m2, self.tire_capacity_j_k, self.engine_capacity_j_k, self.final_drive)):
            raise InputError('configuration', 'invalid inertia/capacity/gearing')
        if self.front_fraction is not None and not 0 <= self.front_fraction <= 1:
            raise InputError('configuration', 'invalid torque fraction')
        if self.model == Model.DYNAMIC and (self.grade != 0 or self.powertrain != Powertrain.COMBUSTION):
            raise InputError('configuration', 'dynamic requires flat combustion')


@dataclass(frozen=True, slots=True)
class Quantity:
    unit: str
    frame: str
    point: str
    unavailable_reason: str | None = None


@dataclass(frozen=True, slots=True)
class Sample:
    values: Mapping[str, float | None]


@dataclass(frozen=True, slots=True)
class NativeRecord:
    configuration: Configuration
    model_version: str
    samples: tuple[Sample, ...]
    quantities: Mapping[str, Quantity]
    binary_sha256: str
    artifact_sha256: str
    events: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Residual:
    quantity: str
    sample: int
    observed: float
    expected: float
    residual: float
    normalized_error: float
    scale: float
    threshold: float
    absolute_tolerance: float
    unit: str
    frame: str
    point: str


@dataclass(frozen=True, slots=True)
class Check:
    check_id: str
    status: str
    reason: str
    residuals: tuple[Residual, ...] = ()
    purpose: str = 'independent_identity'


@dataclass(frozen=True, slots=True)
class Report:
    checks: tuple[Check, ...]
    scientific_status: str = 'unvalidated'


def quantity(name: str, c: Configuration) -> Quantity:
    """Resolve a catalog frame, never a user-selected normalization scale."""
    if name not in CATALOG['quantities']:
        raise InputError('quantity', name)
    spec = CATALOG['quantities'][name]
    frame = spec['frame']
    if frame == 'longitudinal':
        frame = 'road_tangent' if c.grade else 'body_X_forward'
    if frame == 'support':
        frame = 'road_normal' if c.grade else 'body_Z_up'
    return Quantity(spec['unit'], frame, spec['point'])


def _value(record: NativeRecord, row: Sample, name: str) -> float:
    if name not in row.values or row.values[name] is None:
        spec = record.quantities.get(name)
        raise MissingQuantity(name, spec.unavailable_reason if spec and spec.unavailable_reason else 'not supplied by native source')
    spec = record.quantities.get(name)
    if spec != quantity(name, record.configuration):
        raise InputError('units_frame_point', name)
    value = row.values[name]
    if type(value) not in (int, float) or not math.isfinite(value):
        raise InputError('finite_number', name)
    return value


def _residual(name: str, index: int, observed: float, expected: float, c: Configuration,
              threshold: float = MATH_GATE) -> Residual:
    spec = quantity(name, c)
    error = abs(observed - expected) / max(abs(expected), 1.)
    if not math.isfinite(error):
        raise InputError('finite_calculation', name)
    return Residual(name, index, observed, expected, observed - expected, error, 1., threshold,
                    threshold, spec.unit, spec.frame, spec.point)


def _check(check_id: str, calculate: Callable[[], Sequence[Residual]]) -> Check:
    try:
        residuals = tuple(calculate())
        if not residuals:
            return Check(check_id, 'unvalidated', 'no comparisons executed')
        failed = any(r.normalized_error > r.threshold for r in residuals)
        return Check(check_id, 'failed' if failed else 'pass', 'maximum over every compared sample; frozen SI scale=1', residuals)
    except MissingQuantity as exc:
        return Check(check_id, 'unvalidated', f'{exc.quantity}: {exc.reason}')
    except InputError as exc:
        return Check(check_id, 'failed', f'{exc.code}: {exc.detail}')


def _identities(r: NativeRecord, check_id: IdentityCheck) -> list[Residual]:
    c = r.configuration
    out: list[Residual] = []
    angle = math.atan(c.grade)
    normal = c.mass_kg * G * math.cos(angle)
    first = r.samples[0]
    for i, row in enumerate(r.samples):
        def v(key: str) -> float:
            return _value(r, row, key)

        def pair(key: str, expected: float, gate: float = MATH_GATE) -> None:
            out.append(_residual(key, i, v(key), expected, c, gate))

        speed = v('speed_x_m_s')
        match check_id:
            case 'aero.direction':
                relative = speed - c.wind_m_s
                pair('aero_x_N', -.5 * c.density_kg_m3 * c.drag_area_m2 * relative * abs(relative))
                if v('aero_x_N') * relative > 0:
                    raise InputError('aero_sign', 'force accelerates relative air motion')
            case 'mechanics.identity':
                pair('normal_z_N', normal)
                pair('gravity_z_N', -c.mass_kg * G)
                pair('kinetic_J', .5 * c.mass_kg * speed ** 2)
                net = sum(v(k) for k in ('drive_x_N', 'brake_x_N', 'aero_x_N', 'rolling_x_N')) - c.mass_kg * G * math.sin(angle)
                reaction = v('domain_reaction_N') if c.grade else max(0., -net) if speed == 0 else 0.
                pair('acceleration_x_m_s2', (net + reaction) / c.mass_kg)
                pair('mechanical_W', v('shaft_Nm') * v('shaft_rad_s'))
                pair('mechanical_W', v('drive_x_N') * speed)
                pair('wheel_angle_rad', v('position_x_m') / c.radius_m)
            case 'axle.identity':
                if c.wheel_inertia_kg_m2 is None:
                    raise MissingQuantity('wheel_inertia_kg_m2', 'frozen configuration missing')
                pair('normal_z_N', normal)
                pair('gravity_z_N', -c.mass_kg * G)
                pair('contact_x_N', v('front_force_x_N') + v('rear_force_x_N'))
                pair('acceleration_x_m_s2', (v('contact_x_N') + v('aero_x_N') - c.mass_kg * G * math.sin(angle)
                    + (v('domain_reaction_N') if c.model == Model.EXTENDED else 0.)) / c.mass_kg)
                pair('body_kinetic_J', .5 * c.mass_kg * speed ** 2)
                pair('wheel_kinetic_J', .5 * c.wheel_inertia_kg_m2 * (v('front_wheel_rad_s') ** 2 + v('rear_wheel_rad_s') ** 2))
                pair('normal_z_N', v('front_normal_z_N') + v('rear_normal_z_N'))
                for axle in ('front', 'rear'):
                    slip = c.radius_m * v(axle + '_wheel_rad_s') - speed
                    pair(axle + '_slip_velocity_m_s', slip)
                    pair(axle + '_slip_W', v(axle + '_force_x_N') * slip)
                match c.model:
                    case Model.EXTENDED:
                        pair('wheel_source_W', sum(v(a + '_drive_Nm') * v(a + '_wheel_rad_s') for a in ('front', 'rear')))
                        if c.front_fraction is None or c.final_drive is None or not c.gear_ratios:
                            raise MissingQuantity('gearing', 'frozen gear ratios/torque fraction missing')
                        gear = int(v('gear')) if c.powertrain == Powertrain.COMBUSTION else 1
                        if not 1 <= gear <= len(c.gear_ratios):
                            raise InputError('gear', 'outside configured gear ratios')
                        pair('shaft_rad_s', c.gear_ratios[gear - 1] * c.final_drive *
                             (c.front_fraction * v('front_wheel_rad_s') + (1 - c.front_fraction) * v('rear_wheel_rad_s')))
                    case Model.DYNAMIC:
                        pair('rear_port_W', (v('rear_drive_Nm') - v('rear_engine_brake_Nm')) * v('rear_wheel_rad_s'))
                    case Model.LEGACY:
                        raise InputError('applicability', 'legacy has no independent axle states')
                    case unreachable:
                        assert_never(unreachable)
            case 'dynamic.ports':
                pair('shaft_W', v('shaft_Nm') * v('shaft_rad_s'))
                pair('rear_port_W', v('rear_port_Nm') * v('rear_port_rad_s'))
                pair('engine_W', v('shaft_W') + v('accessory_W'))
                pair('shaft_W', v('rear_port_W') + v('transmission_loss_W'))
                pair('front_transmission_Nm', 0., 0.)
                pair('front_drive_Nm', 0., 0.)
                pair('front_engine_brake_Nm', 0., 0.)
            case 'dynamic.inventory':
                pair('initial_fuel_kg', v('remaining_fuel_kg') + v('consumed_fuel_kg'))
                pair('engine_work_J', v('shaft_work_J') + v('accessory_J'))
                pair('shaft_work_J', v('rear_net_work_J') + v('transmission_loss_J'))
                if min(v('remaining_fuel_kg'), v('consumed_fuel_kg'), v('fuel_rate_kg_s')) < 0:
                    raise InputError('fuel_inventory', 'negative stock/consumption/rate')
                if i and (v('consumed_fuel_kg') < _value(r, r.samples[i - 1], 'consumed_fuel_kg')
                          or v('remaining_fuel_kg') > _value(r, r.samples[i - 1], 'remaining_fuel_kg')):
                    raise InputError('fuel_inventory', 'nonmonotone accepted inventory')
                if c.dynamic_mode == 'Overrun':
                    pair('fuel_rate_kg_s', 0., 0.)
                    pair('consumed_fuel_kg', 0., 0.)
            case 'energy.balance':
                potential = c.mass_kg * G * (v('position_x_m') - _value(r, first, 'position_x_m')) * math.sin(angle)
                initial = .5 * c.mass_kg * _value(r, first, 'speed_x_m_s') ** 2
                kinetic = .5 * c.mass_kg * speed ** 2
                match c.model:
                    case Model.LEGACY:
                        pair('energy_residual_J', kinetic - initial + potential - v('work_J') + v('dissipated_J'))
                    case Model.EXTENDED | Model.DYNAMIC:
                        if c.wheel_inertia_kg_m2 is None:
                            raise MissingQuantity('wheel_inertia_kg_m2', 'frozen configuration missing')
                        wheel = .5 * c.wheel_inertia_kg_m2 * sum(v(a + '_wheel_rad_s') ** 2 for a in ('front', 'rear'))
                        initial_wheel = .5 * c.wheel_inertia_kg_m2 * sum(_value(r, first, a + '_wheel_rad_s') ** 2 for a in ('front', 'rear'))
                        brake = 'friction_brake_J' if c.model == Model.DYNAMIC else 'brake_J'
                        pair('mechanical_residual_J', kinetic + wheel - (initial + initial_wheel)
                             - (v('source_work_J') + v('aero_work_J'))
                             + (v('slip_J') + v(brake) + v('rolling_J') + v('engine_brake_J')) + potential)
                    case unreachable:
                        assert_never(unreachable)
                if c.grade:
                    pair('potential_J', potential)
            case 'thermal.identity':
                if c.tire_capacity_j_k is None:
                    raise MissingQuantity('tire_capacity_j_k', 'frozen configuration missing')
                # Sum reservoir temperatures before subtracting the initial sum.
                # This avoids amplified subtraction-association error at s=1 J.
                delta_temperature = v('front_tire_K') + v('rear_tire_K') - _value(r, first, 'front_tire_K') - _value(r, first, 'rear_tire_K')
                if c.model == Model.EXTENDED:
                    delta_temperature = (v('front_tire_K') + v('rear_tire_K')) - (_value(r, first, 'front_tire_K') + _value(r, first, 'rear_tire_K'))
                tire = c.tire_capacity_j_k * delta_temperature
                if c.model == Model.EXTENDED and c.powertrain == Powertrain.COMBUSTION:
                    if c.engine_capacity_j_k is None:
                        raise MissingQuantity('engine_capacity_j_k', 'frozen configuration missing')
                    tire += c.engine_capacity_j_k * (v('engine_K') - _value(r, first, 'engine_K'))
                tire = tire - v('tire_heat_J') + v('tire_cooling_J')
                if c.model == Model.EXTENDED and c.powertrain == Powertrain.COMBUSTION:
                    tire = tire - v('engine_heat_J') + v('engine_cooling_J')
                pair('tire_thermal_residual_J' if c.model == Model.DYNAMIC else 'thermal_residual_J', tire)
            case unreachable:
                assert_never(unreachable)
    return out


def _grid(r: NativeRecord) -> list[Residual]:
    c = r.configuration
    if not r.samples:
        raise InputError('grid', 'empty sample sequence')
    count = math.ceil(c.duration_s / c.step_s)
    if len(r.samples) != count + 1:
        raise InputError('grid', 'requires every accepted sample including initial and terminal')
    out: list[Residual] = []
    for i, row in enumerate(r.samples):
        t = _value(r, row, 'time_s')
        if i and t <= _value(r, r.samples[i - 1], 'time_s'):
            raise InputError('grid', 'duplicate/nonmonotone accepted time')
        out.append(_residual('time_s', i, t, min(i * c.step_s, c.duration_s), c))
        if c.model == Model.DYNAMIC:
            for name, expected in (('fuel_generation', i), ('interval_begin_s', min(max(i - 1, 0) * c.step_s, c.duration_s)), ('interval_end_s', t)):
                out.append(_residual(name, i, _value(r, row, name), expected, c, 0. if name == 'fuel_generation' else MATH_GATE))
    out.append(_residual('speed_x_m_s', 0, _value(r, r.samples[0], 'speed_x_m_s'), c.initial_speed_m_s, c))
    return out


def _analytic_acceleration(c: Configuration) -> float | None:
    if c.model != Model.LEGACY or c.drag_area_m2 or c.rolling or c.brake or c.mapped_aero:
        return None
    a = -G * math.sin(math.atan(c.grade))
    if c.throttle:
        if c.powertrain != Powertrain.ELECTRIC or c.grade:
            return None
        force = c.throttle * 260 * 9 / c.radius_m
        a = force / c.mass_kg
        if (c.initial_speed_m_s + a * c.duration_s) * 9 / c.radius_m >= 90000 / 260 or force >= c.friction * c.mass_kg * G:
            return None
    return a if c.initial_speed_m_s + a * c.duration_s >= 0 else None


def verify(r: NativeRecord) -> Report:
    """Check applicable identities without averaging failures or filling absent data."""
    c = r.configuration
    grid = _check('accepted.grid', lambda: _grid(r))
    if grid.status != 'pass':
        return Report((grid,))
    contract = next((x for x in CATALOG['nativeContracts'] if x['modelVersion'] == r.model_version and x['model'] == c.model), None)
    if contract is None or contract['grade'] != (c.grade != 0) or contract['mapped'] != c.mapped_aero:
        return Report((Check('identity', 'failed', 'unsupported native model/version; generic verifier is separate'),))
    checks = [grid]
    keys: tuple[IdentityCheck, ...] = ('mechanics.identity', 'axle.identity', 'aero.direction', 'energy.balance', 'thermal.identity', 'dynamic.ports', 'dynamic.inventory')
    for key in keys:
        spec = CATALOG['checks'][key]
        if c.model not in spec['models']:
            checks.append(Check(key, 'not_applicable', spec['unavailableReason']))
        elif not c.longitudinal or c.mapped_aero:
            checks.append(Check(key, 'unvalidated', 'catalog v1 covers straight longitudinal, unmapped identities only'))
        else:
            checks.append(_check(key, lambda key=key: _identities(r, key)))
    acceleration = _analytic_acceleration(c)
    if acceleration is None:
        checks.append(Check('analytic.motion', 'not_applicable', 'requires frozen legacy unsaturated constant-force/coast/grade fixture'))
    else:
        def analytic() -> list[Residual]:
            out: list[Residual] = []
            for i, row in enumerate(r.samples):
                t = _value(r, row, 'time_s')
                for name, expected, gate in (('position_x_m', c.initial_speed_m_s * t + acceleration * t * t / 2, ANALYTIC_GATE),
                        ('speed_x_m_s', c.initial_speed_m_s + acceleration * t, ANALYTIC_GATE), ('acceleration_x_m_s2', acceleration, MATH_GATE)):
                    out.append(_residual(name, i, _value(r, row, name), expected, c, gate))
            return out
        checks.append(_check('analytic.motion', analytic))
    closed = c.model == Model.LEGACY and c.duration_s == 10 and not any((c.throttle, c.brake, c.rolling, c.grade, c.wind_m_s, c.drag_area_m2))
    if closed:
        checks.append(_check('energy.closed10', lambda: [_residual('kinetic_J', i,
            .5 * c.mass_kg * _value(r, row, 'speed_x_m_s') ** 2, .5 * c.mass_kg * c.initial_speed_m_s ** 2, c, ANALYTIC_GATE) for i, row in enumerate(r.samples)]))
    else:
        checks.append(Check('energy.closed10', 'not_applicable', 'requires closed legacy 10 s fixture, no external work/losses'))
    checks.append(Check('dynamic.trial_atomicity', 'unvalidated' if c.model == Model.DYNAMIC else 'not_applicable',
                        'CSV has accepted snapshots only; use check_trials with actual seven-stage audit, never synthesize rejected trials'))
    return Report(tuple(checks))


@dataclass(frozen=True, slots=True)
class Trial:
    """Actual trial audit supplied by the solver adapter, not inferred from CSV."""
    accepted: bool
    step_s: float
    generation_before: int
    generation_after: int
    before: Mapping[str, float]
    after: Mapping[str, float]
    stage_rates: tuple[Mapping[str, float], ...]
    begin_s: float
    end_s: float


def check_trials(trials: Sequence[Trial], c: Configuration) -> Check:
    """Independently integrate accepted DP5 rates; rejected trials commit nothing."""
    def calculate() -> list[Residual]:
        out: list[Residual] = []
        names = ('consumed_fuel_kg', 'accessory_J', 'transmission_loss_J', 'shaft_work_J', 'engine_work_J', 'rear_net_work_J')
        previous: Trial | None = None
        for i, trial in enumerate(trials):
            if type(trial.accepted) is not bool or not math.isfinite(trial.step_s) or trial.step_s <= 0:
                raise InputError('trial', 'invalid accepted flag/step')
            if not all(math.isfinite(t) for t in (trial.begin_s, trial.end_s)) or abs(trial.end_s - trial.begin_s - trial.step_s) > MATH_GATE:
                raise InputError('trial_interval', 'actual trial interval must equal internal step')
            if previous is not None and trial.begin_s != (previous.end_s if previous.accepted else previous.begin_s):
                raise InputError('trial_interval', 'trial begins outside last accepted time; duplicate accepted interval')
            if len(trial.stage_rates) != 7:
                raise MissingQuantity('stage_rates', 'seven actual DP54 stage rates required')
            if set(trial.before) != set(names) or set(trial.after) != set(names) or any(set(s) != set(names) for s in trial.stage_rates):
                raise MissingQuantity('trial_inventory', 'complete fuel and work accumulators required')
            if previous is not None and (trial.before != previous.after or trial.generation_before != previous.generation_after):
                raise InputError('trial_continuity', 'discontinuous or resubmitted trial')
            if trial.generation_after != trial.generation_before + int(trial.accepted):
                raise InputError('generation', 'accepted commit must increment exactly once; rejection never increments')
            for key in names:
                values = [trial.before[key], trial.after[key], *(s[key] for s in trial.stage_rates)]
                if any(type(v) not in (float, int) or not math.isfinite(v) for v in values):
                    raise InputError('trial', 'nonfinite audit')
                delta = trial.step_s * sum(w * stage[key] for w, stage in zip(DP5, trial.stage_rates, strict=True)) if trial.accepted else 0.
                out.append(_residual(key, i, trial.after[key] - trial.before[key], delta, c, MATH_GATE if trial.accepted else 0.))
            previous = trial
        return out
    if c.model != Model.DYNAMIC:
        return Check('dynamic.trial_atomicity', 'not_applicable', 'dynamic DP54 only')
    return _check('dynamic.trial_atomicity', calculate)


def convergence(records: Sequence[NativeRecord]) -> Check:
    """Matched h/h2/h4; platforms, reversals and events never become passes."""
    if len(records) != 3:
        return Check('convergence.smooth', 'failed', 'three actual records required')
    c = records[0].configuration
    if c.model == Model.DYNAMIC:
        return Check('convergence.smooth', 'not_applicable', 'no approved dynamic public h/h2/h4 triple')
    if c.model == Model.EXTENDED:
        return Check('convergence.smooth', 'unvalidated', 'internal adaptive stepping/event domain needs separate approved method')
    for i, r in enumerate(records):
        if replace(r.configuration, step_s=c.step_s) != c or r.configuration.step_s != c.step_s / 2 ** i or r.model_version != records[0].model_version or r.binary_sha256 != records[0].binary_sha256:
            return Check('convergence.smooth', 'failed', 'configuration/model/binary mismatch or grid not h/h2/h4')
        if r.events:
            return Check('convergence.smooth', 'unvalidated', 'eventful interval')
        if _check('accepted.grid', lambda r=r: _grid(r)).status != 'pass':
            return Check('convergence.smooth', 'failed', 'invalid actual accepted grid')
    if records[2].configuration.step_s < .0005:
        return Check('convergence.smooth', 'not_applicable', 'finest step outside frozen domain')
    residuals: list[Residual] = []
    diagnostics: list[str] = []
    try:
        for name in ('position_x_m', 'speed_x_m_s', 'work_J', 'dissipated_J'):
            y0, y1, y2 = (_value(r, r.samples[-1], name) for r in records)
            d01, d12 = y1 - y0, y2 - y1
            platform = max(abs(d01), abs(d12)) <= 64 * sys.float_info.epsilon * max(abs(y0), abs(y1), abs(y2), 1.)
            if platform or d01 * d12 <= 0 or abs(d12) >= abs(d01):
                return Check('convergence.smooth', 'unvalidated', f'{name}: platform/nonmonotone; d01={d01!r}; d12={d12!r}', tuple(residuals))
            p = math.log2(abs(d01 / d12))
            richardson = y2 + d12 / (2 ** p - 1)
            gci = 1.25 * abs(d12) / max(abs(y2), 1.) / (2 ** p - 1)
            diagnostics.append(f'{name}: d01={d01!r}, d12={d12!r}, p={p!r}, Richardson={richardson!r}, GCI={gci!r}')
            residuals.append(_residual(name, 2, y1, y2, c, CONVERGENCE_GATE))
    except MissingQuantity as exc:
        return Check('convergence.smooth', 'unvalidated', f'{exc.quantity}: {exc.reason}')
    except InputError as exc:
        return Check('convergence.smooth', 'failed', f'{exc.code}: {exc.detail}')
    return Check('convergence.smooth', 'failed' if any(x.normalized_error > x.threshold for x in residuals) else 'pass', '; '.join(diagnostics), tuple(residuals))


def read_native(path: Path, configuration: Configuration, binary_sha256: str) -> NativeRecord:
    """Read actual native CSV bytes, bind manifest hash and reject mixed identities.

    This is a numerical adapter, not a seal/storage verifier. The caller owns
    source/binary/configuration provenance and must pass the actual frozen config.
    """
    raw = path.read_bytes()
    manifest = json.loads(Path(str(path) + '.manifest.json').read_bytes())
    digest = hashlib.sha256(raw).hexdigest()
    if digest != manifest['csv_sha256']:
        raise InputError('csv_hash', 'manifest differs from actual bytes')
    contract = next((x for x in CATALOG['nativeContracts'] if x['modelVersion'] == manifest['model_version'] and x['model'] == configuration.model), None)
    if (contract is None or type(manifest.get('model')) is not str or manifest['model'] != contract['model']
            or any(manifest[k] != contract[v] for k, v in (('csv_schema', 'csvSchema'), ('manifest_schema', 'manifestSchema'), ('integrator', 'integrator')))):
        raise InputError('native_identity', 'unsupported or mixed schema/model/integrator')
    first_line = raw.decode('utf-8').splitlines()[0]
    if configuration.model == Model.DYNAMIC:
        if not first_line.startswith('# descriptor='):
            raise InputError('csv_identity', 'native descriptor missing')
        descriptor = json.loads(first_line.removeprefix('# descriptor='))
        if any(descriptor[key] != manifest[key] for key in ('model', 'model_version', 'csv_schema', 'integrator')):
            raise InputError('csv_identity', 'native descriptor and manifest disagree')
    elif first_line != f"# schema={manifest['csv_schema']}; model={manifest['model_version']}; validation=unvalidated":
        raise InputError('csv_identity', 'native header and manifest disagree')
    reader = csv.DictReader(io.StringIO('\n'.join(line for line in raw.decode('utf-8').splitlines() if not line.startswith('#'))))
    if reader.fieldnames is None or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise InputError('csv_header', 'missing/duplicate columns')
    aliases = {'position_m': 'position_x_m', 'speed_m_s': 'speed_x_m_s', 'acceleration_m_s2': 'acceleration_x_m_s2',
        'road_distance_m': 'position_x_m', 'speed_t_m_s': 'speed_x_m_s', 'acceleration_t_m_s2': 'acceleration_x_m_s2',
        'drive_t_N': 'drive_x_N', 'brake_t_N': 'brake_x_N', 'aero_t_N': 'aero_x_N', 'rolling_t_N': 'rolling_x_N',
        'normal_n_N': 'normal_z_N', 'gravity_world_z_N': 'gravity_z_N', 'front_normal_n_N': 'front_normal_z_N', 'rear_normal_n_N': 'rear_normal_z_N'}
    if configuration.model == Model.DYNAMIC:
        aliases['generation'] = 'fuel_generation'
    samples: list[Sample] = []
    specs: dict[str, Quantity] = {}
    for source in reader:
        if None in source:
            raise InputError('csv_row', 'excess cells')
        values: dict[str, float | None] = {}
        for column, text in source.items():
            key = aliases.get(column, column)
            if key not in CATALOG['quantities']:
                continue
            if key in values:
                raise InputError('csv_alias', 'duplicate semantic quantity')
            values[key] = None if text == '' or text is None else float(text)
            base = quantity(key, configuration)
            specs[key] = replace(base, unavailable_reason='native column is empty') if values[key] is None else base
        samples.append(Sample(values))
    if len(raw) != manifest['csv_bytes']:
        raise InputError('csv_bytes', 'manifest differs from actual byte count')
    if configuration.model == Model.DYNAMIC and len(samples) != manifest['csv_rows']:
        raise InputError('csv_rows', 'manifest differs from actual row count')
    return NativeRecord(configuration, manifest['model_version'], tuple(samples), specs, binary_sha256, digest,
                        tuple(str(e) for e in manifest.get('events', ())))


def compare_replay(original: NativeRecord, replayed: NativeRecord) -> Check:
    """Same native implementation comparison; never independent physics evidence."""
    if (original.configuration != replayed.configuration or original.model_version != replayed.model_version
            or original.binary_sha256 != replayed.binary_sha256 or original.quantities != replayed.quantities
            or len(original.samples) != len(replayed.samples)):
        return Check('replay.native', 'failed', 'identity/configuration/grid mismatch', purpose='reproducibility_only')
    if any(_check('accepted.grid', lambda r=r: _grid(r)).status != 'pass' for r in (original, replayed)):
        return Check('replay.native', 'failed', 'incomplete/invalid accepted grid', purpose='reproducibility_only')
    error = 0.
    names = original.samples[0].values
    scales = {key: max((abs(s.values[key]) for s in original.samples if s.values.get(key) is not None), default=0.) or 1. for key in names}
    for a, b in zip(original.samples, replayed.samples, strict=True):
        if set(a.values) != set(b.values):
            return Check('replay.native', 'failed', 'quantity set mismatch', purpose='reproducibility_only')
        for key, x in a.values.items():
            y = b.values[key]
            if x is None or y is None:
                if x != y:
                    return Check('replay.native', 'failed', 'availability mismatch', purpose='reproducibility_only')
                continue
            if not math.isfinite(x) or not math.isfinite(y):
                return Check('replay.native', 'failed', 'nonfinite replay', purpose='reproducibility_only')
            scale = scales[key]
            if key in ('time_s', 'fuel_generation', 'interval_begin_s', 'interval_end_s') and x != y:
                return Check('replay.native', 'failed', 'exact time/generation mismatch', purpose='reproducibility_only')
            error = max(error, abs(x - y) / scale)
    return Check('replay.native', 'pass' if error <= 1e-6 else 'failed', f'native normalized maximum={error!r}; threshold=1e-6; not a second physics implementation', purpose='reproducibility_only')
