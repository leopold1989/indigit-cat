#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
# How to run from the repository root:
# python3 .omo/evidence/prototype/wave-a/task-5/independent-oracle/oracle.py
"""Recompute the assumed DES-062 §8 fixtures; stop at the first discrepancy."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from fractions import Fraction as Q
from math import isqrt
from pathlib import Path
from typing import Final, Literal, NamedTuple, Union

Scalar = Union[int, Q, str, bool]
Vector = tuple[Q, ...]
Matrix = tuple[Vector, ...]
Leaves = tuple[tuple[int, Vector, Matrix], ...]
InputDecision = Literal["Accept", "InvalidInertia", "DuplicateMassOwnership"]
DES_HASH: Final = "e9a825dc558013675e9a99149da07b5417f3b4ade7c634108b734c465ab3ae53"
A1: Final = Q("1e-10")


class Finding(Exception):
    """An oracle value disagrees with the frozen reference."""


def check(field: str, unit: str, value: Scalar, ref: Scalar) -> None:
    """Emit a CSV row; SI comparisons use S=1 in the declared unit."""
    exact = unit == "exact"
    delta = None if exact else Q(value) - Q(ref)
    error = None if delta is None else abs(delta) / max(abs(Q(ref)), 1)
    passed = value == ref if error is None else error <= A1
    row(field, unit, value, ref, "equal" if exact and passed else "different" if exact else delta,
        error, "PASS" if passed else "FAIL")
    if not passed:
        raise Finding(field, value, ref)


def row(*cells: Scalar | None) -> None:
    csv.writer(sys.stdout, lineterminator="\n").writerow(cells)


def inputs(case: str, **values: Scalar | Vector | Matrix | tuple[int, ...]) -> None:
    """Emit the fixture inputs as compact JSON in a dedicated CSV row."""
    row(f"{case}.inputs", "input", json.dumps(values, default=str, separators=(",", ":")), "", "", "", "INPUT")


def vec(*values: int | str) -> Vector:
    return tuple(Q(value) for value in values)


def diag(x: int, y: int, z: int) -> Matrix:
    return vec(x, 0, 0), vec(0, y, 0), vec(0, 0, z)


def dot(a: Vector, b: Vector) -> Q:
    return sum((x * y for x, y in zip(a, b)), Q(0))


def components(field: str, unit: str, values: Vector, refs: Vector) -> None:
    if len(values) != len(refs):
        raise Finding(field + ".length", len(values), len(refs))
    for i, (value, ref) in enumerate(zip(values, refs)):
        check(f"{field}[{i}]", unit, value, ref)


def inertia_rows(field: str, values: Matrix, refs: Matrix) -> None:
    if len(values) != len(refs):
        raise Finding(field + ".rows", len(values), len(refs))
    for i, (value, ref) in enumerate(zip(values, refs)):
        components(f"{field}[{i}]", "kg*m^2", value, ref)


def center(leaves: Leaves) -> Vector:
    return tuple(sum(m * p[j] for m, p, _ in leaves) / sum(m for m, _, _ in leaves)
                 for j in range(3))


def locked_inertia(leaves: Leaves, cg: Vector) -> Matrix:
    """Sum squared perpendicular offsets on the diagonal and products off it."""
    def parallel_axis(d: Vector, i: int, j: int) -> Q:
        if i == j:
            return dot(d, d) - d[i] ** 2
        return -d[i] * d[j]

    return tuple(tuple(sum((
        local[i][j] + m * parallel_axis(tuple(x - y for x, y in zip(p, cg)), i, j)
        for m, p, local in leaves
    ), Q(0)) for j in range(3)) for i in range(3))


def o1() -> None:
    r2 = (vec(0, -1, 0), vec(1, 0, 0), vec(0, 0, 1))
    t2, local_c2, principal2 = vec(0, 1, 1), vec(1, 0, 0), vec(3, 4, 5)
    c2 = tuple(t + dot(row, local_c2) for t, row in zip(t2, r2))
    i2 = tuple(tuple(sum((a[k] * b[k] * principal2[k] for k in range(3)), Q(0))
                     for b in r2) for a in r2)
    leaves = ((2, vec(1, 0, 0), diag(2, 3, 4)), (3, c2, i2))
    inputs("O1", m1_kg=2, m2_kg=3, c1_B_m=leaves[0][1], I1_B_kg_m2=leaves[0][2],
           t2_B_m=t2, c2_local_m=local_c2, R2_B_local=r2, I2_principal_kg_m2=principal2,
           vG_m_s=vec(2, 0, 0), omega_rad_s=vec(0, 0, 1), g_m_s2=10)
    mass, cg = sum(m for m, _, _ in leaves), center(leaves)
    locked = locked_inertia(leaves, cg)
    separation = tuple(a - b for a, b in zip(leaves[0][1], c2))
    reduced_mass = Q(leaves[0][0] * leaves[1][0], mass)
    check("O1.M", "kg", mass, 5)
    components("O1.c2", "m", c2, vec(0, 2, 1))
    inertia_rows("O1.I2_B", i2, diag(4, 3, 5))
    components("O1.G", "m", cg, vec("2/5", "6/5", "3/5"))
    components("O1.d", "m", separation, vec(1, -2, -1))
    check("O1.reduced_mass", "kg", reduced_mass, "6/5")
    for i, row in enumerate((vec(5, 2, 1), vec(2, 2, -2), vec(1, -2, 5))):
        components(f"O1.D[{i}]", "m^2", tuple(
            (dot(separation, separation) if i == j else Q(0)) - separation[i] * dj
            for j, dj in enumerate(separation)
        ), row)
    inertia_rows("O1.I_G", locked, (vec(12, "12/5", "6/5"), vec("12/5", "42/5", "-12/5"),
                                      vec("6/5", "-12/5", 15)))
    check("O1.K", "J", (mass * 2**2 + locked[2][2]) / 2, "17.5")
    check("O1.Ug", "J", mass * 10 * cg[2], 30)
    unrotated = (leaves[0], (3, tuple(t + c for t, c in zip(t2, local_c2)), diag(3, 4, 5)))
    unrotated_cg = center(unrotated)
    check("O1.omitted_rotation_changes_CG", "exact", unrotated_cg != cg, True)
    check("O1.omitted_rotation_changes_tensor", "exact", locked_inertia(unrotated, unrotated_cg) != locked, True)
    check("O1.v1_exact_lateral", "exact", cg[1] == 0, False)
    check("O1.near_zero_v1_exact_lateral", "exact", Q("1e-12") == 0, False)


def o2() -> None:
    x, y, cross = vec(2, 2, -1, -1), vec(1, -1, 1, -2), vec(1, -1, -1, 1)
    cg, wheel_z = vec(".5", ".3", ".6"), Q(".3")
    mass, unsprung, g, preload = 1000, 50, 10, -2000
    inputs("O2", P_x_m=x, P_y_m=y, P_z_m=0, U_z_m=wheel_z, G_m=cg, M_kg=mass, mu_kg=unsprung,
           g_m_s2=g, C0_N=preload, cross=cross, ks_N_m=100000, kt_N_m=1000000, L_m=Q(".5"),
           altered_RR_y_m=-1)
    sprung = mass - 4 * unsprung
    s = tuple((mass * c - unsprung * sum(row)) / sprung
              for c, row in zip(cg, (x, y, (wheel_z,) * 4)))
    weight, mx, my = mass * g, mass * g * cg[0], mass * g * cg[1]
    # First solve axle totals, then left-right differences. The y row on
    # the rear axle is 3/2 times its difference minus half its total.
    front = (mx + weight) / 3
    rear = weight - front
    dr = (my - preload + rear / 2) * Q(2, 5)
    df = preload + dr
    loads = ((front + df) / 2, (front - df) / 2, (rear + dr) / 2, (rear - dr) / 2)
    springs = tuple(n - unsprung * g for n in loads)
    components("O2.S0", "m", s, vec("1/2", "7/16", "27/40"))
    components("O2.N", "N", loads, vec(3000, 2000, 4000, 1000))
    for name, unit, row, ref in (("weight", "N", vec(1, 1, 1, 1), weight),
                                  ("x", "N*m", x, mx), ("y", "N*m", y, my),
                                  ("cross", "N", cross, preload)):
        check(f"O2.residual.{name}", unit, dot(row, loads) - ref, 0)
    components("O2.f", "N", springs, vec(2500, 1500, 3500, 500))
    check("O2.spring_weight", "N", sum(springs), sprung * g)
    check("O2.spring_y", "N*m", dot(y, springs), sprung * g * s[1])
    for name, stiffness, forces, ref, limit in (
        ("e0", 100000, springs, vec(".025", ".015", ".035", ".005"), Q(".20")),
        ("d0", 1000000, loads, vec(".003", ".002", ".004", ".001"), Q(".12") * wheel_z),
    ):
        compression = tuple(force / stiffness for force in forces)
        components(f"O2.{name}", "m", compression, ref)
        check(f"O2.{name}_in_domain", "exact", all(0 < d <= limit for d in compression), True)
    check("O2.Ug", "J", weight * cg[2], 6000)
    check("O2.spring_length_at_reference_positive", "exact", Q(".5") > 0, True)
    equal = (Q(weight, 4),) * 4
    check("O2.equal_load_x_residual", "N*m", dot(x, equal) - mx, 0)
    check("O2.equal_load_y_residual", "N*m", dot(y, equal) - my, -5500)
    check("O2.equal_load_cross_residual", "N", dot(cross, equal) - preload, 2000)
    check("O2.changed_RR_y_residual_at_original_loads", "N*m", dot(vec(1, -1, 1, -1), loads) - my, 1000)
    check("O2.original_rear_track_representable", "exact", y[2] == -y[3], False)


def o3() -> None:
    s, ratio, torque, eta = 20, 2, 25, Q(".9")
    voc, resistance, dc, capacity = 120, Q(".1"), 1190, 10000
    inputs("O3", s_rad_s=s, ratio=ratio, torque_N_m=torque, efficiency=eta, Voc_V=voc, R_ohm=resistance,
           Pdc_W=dc, Qcap_C=capacity, C_J_K=1000, H_W_K=10, T_K=303, Tenv_K=300,
           carrier_rad_s=2, electric_duration_s=2)
    omega, output = s * ratio, torque * ratio * eta
    shaft, wheel = omega * torque, s * output
    gear, edu = shaft - wheel, dc - shaft
    delta = voc**2 - 4 * resistance * dc
    root = Q(isqrt(delta.numerator), isqrt(delta.denominator))
    check("O3.root_squared_residual", "V^2", root**2 - delta, 0)
    current = 2 * dc / (voc + root)
    voltage, loss = voc - resistance * current, resistance * current**2
    cooling, heat_capacity = 10 * (303 - 300), 1000
    stored_heat = gear + edu + loss - cooling
    rotor, carrier = output * (s + 2), -output * 2
    for field, unit, value, ref in (
        ("nu", "rad/s", omega, 40), ("T", "N*m", output, 45),
        ("shaft", "W", shaft, 1000), ("wheel", "W", wheel, 900), ("gear", "W", gear, 100),
        ("edu", "W", edu, 190), ("I", "A", current, 10), ("V", "V", voltage, 119),
        ("dc", "W", voltage * current, dc), ("battery_loss", "W", loss, 10),
        ("battery_depletion", "W", voc * current, 1200), ("cooling", "W", cooling, 30),
        ("stored_heat", "W", stored_heat, 270), ("Tdot", "K/s", stored_heat / heat_capacity, ".27"),
        ("total_rate", "W", wheel + stored_heat - voc * current, -cooling),
        ("SOCdot", "1/s", -current / capacity, "-.001"), ("2s_SOC", "1", -2 * current / capacity, "-.002"),
        ("2s_Qout", "C", 2 * current, 20), ("2s_battery_depletion", "J", 2 * voc * current, 2400),
        ("2s_terminal", "J", 2 * voltage * current, 2380), ("2s_Joule", "J", 2 * loss, 20),
        ("2s_omitted_battery_heat", "J", 2 * (voc - voltage) * current, 20),
        ("double_gear_heat", "W", wheel + stored_heat + gear - voc * current + cooling, 100),
        ("rotor", "W", rotor, 990), ("carrier", "W", carrier, -90),
        ("net_drive", "W", rotor + carrier, 900), ("absolute_speed_overcount", "W", rotor - wheel, 90),
    ):
        check(f"O3.{field}", unit, value, ref)


def o4() -> None:
    g, r_loaded, r_eff = Q("9.80665"), Q(".30"), Q(".32")
    p = (vec("1.2", ".8", 0), vec("1.2", "-.8", 0), vec("-1.6", ".75", 0), vec("-1.6", "-.75", 0))
    u = tuple((x, y, r_loaded) for x, y, _ in p)
    sprung = (1400, vec("1/35", 0, "41/70"), diag(500, 1800, 2000))
    leaves = (sprung, *((50, c, diag(1, 2, 1)) for c in u))
    mass, cg = sum(m for m, _, _ in leaves), center(leaves)
    # Independently use the frozen DES-031 v1 inputs.
    a, b, tf, tr, h = vec("1.2", "1.6", "1.6", "1.5", ".55")
    legacy_ms, legacy_mu = 1400, 50
    legacy_loaded, legacy_eff, legacy_j = vec(".30", ".32", 2)
    inputs("O4", new_P_B_m=p, new_S_B_m=sprung[1], new_ms_kg=sprung[0], new_mu_kg=50,
           Is_B_kg_m2=sprung[2], Iu_B_kg_m2=diag(1, 2, 1), Rloaded_m=r_loaded, Reff_m=r_eff,
           J_kg_m2=2, g_m_s2=g, legacy_a_b_tf_tr_h_m=vec("1.2", "1.6", "1.6", "1.5", ".55"),
           legacy_ms_kg=legacy_ms, legacy_mu_kg=legacy_mu, legacy_Rloaded_Reff_J=vec(".30", ".32", 2))
    legacy_mass = legacy_ms + 4 * legacy_mu
    legacy_cg = (Q(0), Q(0), h)
    half_tracks = (tf / 2, tr / 2)
    legacy_p = tuple((x, sign * half_track, Q(0)) for x, half_track in zip((a, -b), half_tracks)
                     for sign in (1, -1))
    legacy_u = tuple((x, y, z + legacy_loaded) for x, y, z in legacy_p)
    legacy_s = tuple((legacy_mass * legacy_cg[j] - legacy_mu * sum(c[j] for c in legacy_u))
                     / legacy_ms for j in range(3))
    legacy_leaves = ((legacy_ms, legacy_s, diag(500, 1800, 2000)),
                     *((legacy_mu, c, diag(1, 2, 1)) for c in legacy_u))
    check("O4.M", "kg", mass, 1600)
    components("O4.G0", "m", cg, vec(0, 0, ".55"))
    check("O4.G0_exact_legacy_horizontal", "exact", cg[:2] == vec(0, 0), True)
    check("O4.L", "m", a + b, "2.8")
    check("O4.front_fraction", "1", b / (a + b), "4/7")
    check("O4.Ug", "J", mass * g * cg[2], "8629.852")
    locked = locked_inertia(leaves, cg)
    inertia_rows("O4.I_G", locked, (
        vec("17879/28", 0, "-80/7"), vec(0, "15564/7", 0), vec("-80/7", 0, "70711/28")))
    inertia_rows("O4.v1.I_G", locked_inertia(legacy_leaves, legacy_cg), locked)
    components("O4.N", "N", tuple(mass * g * d / (2 * (a + b)) for d in (b, b, a, a)),
               vec("4483.04", "4483.04", "3362.28", "3362.28"))
    for i, (point, legacy_point, wheel, legacy_wheel) in enumerate(zip(p, legacy_p, u, legacy_u)):
        check(f"O4.P[{i}]_exact", "exact", legacy_point == point, True)
        components(f"O4.W[{i}]=U[{i}]", "m", legacy_wheel, wheel)
        check(f"O4.Rloaded[{i}]", "m", legacy_wheel[2] - legacy_point[2], r_loaded)
        check(f"O4.Reff[{i}]", "m", legacy_eff, r_eff)
        check(f"O4.Reff[{i}]_distinct", "exact", legacy_eff != legacy_loaded, True)
        check(f"O4.J[{i}]", "kg*m^2", legacy_j, 2)
        check(f"O4.J[{i}]_minus_spin_bound", "kg*m^2", legacy_j - leaves[i + 1][2][1][1], 0)
    for i, (legacy_leaf, leaf) in enumerate(zip(legacy_leaves, leaves)):
        check(f"O4.partition[{i}].mass", "kg", legacy_leaf[0], leaf[0])
        components(f"O4.partition[{i}].CG", "m", legacy_leaf[1], leaf[1])
        inertia_rows(f"O4.partition[{i}].I", legacy_leaf[2], leaf[2])
    half_track_at_s = (tr + (tf - tr) * (legacy_s[0] + b) / (a + b)) / 2
    check("O4.S0_inside_legacy_support", "exact", -b < legacy_s[0] < a
          and abs(legacy_s[1]) < half_track_at_s, True)
    check("O4.outside_support_counterexample", "exact", abs(half_track_at_s + Q("1/100")) < half_track_at_s, False)
    check("O4.spin_above_bound_counterexample", "exact", legacy_j + Q("1/100") <= leaves[1][2][1][1], False)


def inertia_decision(principal: Vector) -> InputDecision:
    """Check positive inertia and the principal triangle inequalities for a rigid leaf."""
    largest = max(principal)
    if min(principal) <= 0 or largest > sum(principal) - largest:
        return "InvalidInertia"
    return "Accept"


def ownership_decision(direct_ids: tuple[int, ...], pack_members: tuple[int, ...]) -> InputDecision:
    """Each directly owned or pack-covered mass element can be counted only once."""
    owned = set()
    for mass_id in (*direct_ids, *pack_members):
        if mass_id in owned:
            return "DuplicateMassOwnership"
        owned.add(mass_id)
    return "Accept"


def decision(field: str, actual: InputDecision, expected: InputDecision) -> None:
    """Distinguish an expected input rejection from a failed oracle check."""
    matches = actual == expected
    verdict = ("ACCEPT" if actual == "Accept" else "REJECT") if matches else "FAIL"
    row(field, "exact", actual, expected, "equal" if matches else "different", None, verdict)
    if not matches:
        raise Finding(field, actual, expected)


def failures() -> None:
    inertia_cases: Final = (
        ("indefinite", vec(-1, 3, 4), "InvalidInertia", -1, -1),
        ("spd_unrealizable", vec(1, 1, 3), "InvalidInertia", 1, "-.5"),
        ("singular", vec(0, 2, 2), "InvalidInertia", 0, 0),
        ("legal_boundary", vec(1, 1, 2), "Accept", 1, 0),
    )
    for name, principal, expected, min_i, min_c in inertia_cases:
        field = f"F1.{name}"
        inputs(field, principal_kg_m2=principal)
        decision(f"{field}.decision", inertia_decision(principal), expected)
        second_moment = tuple(sum(principal) / 2 - i for i in principal)
        check(f"{field}.min_I", "kg*m^2", min(principal), min_i)
        check(f"{field}.min_Cmass", "kg*m^2", min(second_moment), min_c)

    ownership_cases: Final = (
        ("direct", (1, 2, 2), (), "DuplicateMassOwnership", 1, 8),
        ("pack_overlap", (2,), (1, 2), "DuplicateMassOwnership", 1, 8),
        ("pack_only", (), (1, 2), "Accept", 0, 5),
    )
    for name, direct_ids, pack_members, expected, excess, mass in ownership_cases:
        field = f"F2.{name}"
        inputs(field, mass_by_leaf_id_1_2_kg=(2, 3), direct_massElementIds=direct_ids,
               counted_pack_member_massElementIds=pack_members)
        decision(f"{field}.decision", ownership_decision(direct_ids, pack_members), expected)
        ids = (*direct_ids, *pack_members)
        check(f"{field}.excess_ownership_count", "exact", len(ids) - len(set(ids)), excess)
        check(f"{field}.naive_mass", "kg", sum((2, 3)[i - 1] for i in ids), mass)


class Accepted(NamedTuple):
    """Frozen reference transaction state, including its only published journal."""

    y: Vector
    time: Q
    anchor: str
    mode: str
    events: tuple[str, ...]
    cursor: int
    solver_cache: Q
    accepted_steps: int
    rejected_steps: int
    snapshot: str
    journal: tuple[bytes, ...]
    complete: bool


class MechanicalSolveFailure(NamedTuple):
    stage: int
    time: Q
    pivot: Q
    prefix: Accepted


def snapshot(y: Vector, time: Q) -> str:
    return json.dumps((time, y), default=str, separators=(",", ":"))


def reference_request(before: Accepted, fail_late: bool) -> tuple[Accepted, MechanicalSolveFailure | None]:
    """Run two prescribed microsteps with one final commit; no vehicle RHS."""
    h = Q("1e-6")
    trial = before
    for stage in (1, 2):
        pivot = Q(0) if fail_late and stage == 2 else Q(1)
        if pivot == 0:  # singular scalar mechanical solve at the second midpoint
            return before, MechanicalSolveFailure(stage, trial.time + h / 2, pivot, trial)
        y = list(trial.y)
        y[14] += h / pivot  # scalar a=1/pivot at the prescribed mechanical stage
        y[28] += 900 * h
        y[38] -= 10 * h / 10000
        y[39] += Q(270, 1000) * h
        for slot, rate in ((40, 10), (41, 1190), (42, 1190), (44, 10),
                           (45, 190), (46, 100), (48, 30)):
            y[slot] += rate * h
        at = trial.time + h
        view = snapshot(tuple(y), at)
        trial = trial._replace(
            y=tuple(y), time=at, mode="advancing", events=(*trial.events, f"stage-{stage}"),
            cursor=trial.cursor + 1, solver_cache=h, accepted_steps=trial.accepted_steps + 1,
            snapshot=view, journal=(*trial.journal, view.encode("ascii") + b"\n"),
        )
    return trial._replace(mode="complete", complete=True), None


def journal_bytes(state: Accepted) -> str:
    """Expose the complete byte sequence as reversible hex."""
    return b"".join(state.journal).hex()


def rollback_checks(after: Accepted, before: Accepted, label: str) -> None:
    """Compare each public slot plus the full metadata, snapshot and journal."""
    for i, (actual, expected) in enumerate(zip(after.y, before.y)):
        check(f"{label}.Y[{i}]", "exact", actual, expected)
    check(f"{label}.Y.length", "exact", len(after.y), len(before.y))
    for name in ("time", "anchor", "mode", "events", "cursor", "solver_cache", "accepted_steps",
                 "rejected_steps", "snapshot", "complete"):
        check(f"{label}.{name}", "exact", str(getattr(after, name)), str(getattr(before, name)))
    check(f"{label}.journal_count", "exact", len(after.journal), len(before.journal))
    check(f"{label}.journal_bytes_hex", "exact", journal_bytes(after), journal_bytes(before))


def f3() -> None:
    inputs("F3", h_s=Q("1e-6"), current_A=10, Qcap_C=10000, C_J_K=1000, T0_K=303,
           SOC0=Q(".6"), battery_W=10, edu_W=190, gear_W=100, boundary_W=30,
           failure_pivot=0, healthy_pivot=1, failure_stage=2)
    y0 = vec(*([0] * 38), ".6", 303, *([0] * 11))
    initial_view = snapshot(y0, Q(0))
    before = Accepted(y0, Q(0), initial_view, "ready", ("initial",), 0, Q(0), 0, 0,
                      initial_view, (initial_view.encode("ascii") + b"\n",), False)
    after, failure = reference_request(before, fail_late=True)
    if failure is None:
        raise Finding("F3.failure", "missing", "MechanicalSolveFailure")
    prefix = failure.prefix
    check("F3.failure.code", "exact", type(failure).__name__, "MechanicalSolveFailure")
    check("F3.failure.stage", "exact", failure.stage, 2)
    check("F3.failure.time_s", "exact", failure.time, Q("1.5e-6"))
    check("F3.failure.pivot", "exact", failure.pivot, 0)
    check("F3.prefix.time_s", "exact", prefix.time, Q("1e-6"))
    check("F3.prefix.accepted_steps", "exact", prefix.accepted_steps, 1)
    check("F3.prefix.journal_count", "exact", len(prefix.journal), 2)
    check("F3.prefix.journal_bytes_hex", "exact", journal_bytes(prefix),
          journal_bytes(before) + (prefix.snapshot.encode("ascii") + b"\n").hex())
    check("F3.prefix.snapshot_changed", "exact", prefix.snapshot != before.snapshot, True)
    check("F3.prefix.precedes_failure", "exact", before.time < prefix.time < failure.time, True)
    for slot, unit, delta in ((38, "1", "-1e-9"), (40, "C", "1e-5"), (39, "K", "2.7e-7"),
                              (44, "J", "1e-5"), (45, "J", "1.9e-4"), (46, "J", "1e-4"),
                              (48, "J", "3e-5")):
        check(f"F3.prefix.delta_Y[{slot}]_{unit}", "exact", prefix.y[slot] - before.y[slot], Q(delta))
    check("F3.prefix.heat_storage_delta_J", "exact", 1000 * (prefix.y[39] - before.y[39]), Q("2.7e-4"))
    check("F3.public.heat_storage_delta_J", "exact", 1000 * (after.y[39] - before.y[39]), 0)
    rollback_checks(after, before, "F3.public")
    retried, retry_error = reference_request(after, fail_late=False)
    clean, clean_error = reference_request(before, fail_late=False)
    check("F3.retry.success", "exact", retry_error is None and clean_error is None and retried.complete, True)
    check("F3.retry.end_time_s", "exact", retried.time, Q("2e-6"))
    check("F3.retry.journal_count", "exact", len(retried.journal), 3)
    check("F3.retry.matches_clean", "exact", retried == clean, True)


def main() -> int:
    design = Path(__file__).resolve().parents[6] / "docs/design/DES-062.md"
    row("field", "unit", "calculated_or_input", "expected", "difference", "normalized_error", "verdict")
    try:
        check("DES-062.sha256", "exact", hashlib.sha256(design.read_bytes()).hexdigest(), DES_HASH)
        o1()
        o2()
        o3()
        o4()
        failures()
        f3()
    except Finding as finding:
        print(f"FINDING (field, calculated, reference): {finding}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
