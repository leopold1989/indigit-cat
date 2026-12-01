#!/usr/bin/env python3
"""Issue 44 algebraic energy-boundary oracle.

Recomputes assumed SI identities for sign and double-count checks. It does
not execute the vehicle binary, does not invent a fuel lower heating value,
and does not claim a measured vehicle result.

Commands:
  python3 tools/issue-44-energy-boundary-oracle.py happy
  python3 tools/issue-44-energy-boundary-oracle.py failure

happy exits 0 when every admitted identity closes and chemical closure stays
unsupported. failure exits 2 when the injected ohmic double-count and the
invented-LHV heat are both detected. Exit 1 means the oracle itself missed a
required check.
"""

from __future__ import annotations

import json
import math
import sys

ABS_W = 1e-8
ABS_J = 1e-8
ORACLE_ID = "issue-44-energy-boundary-oracle-2"


class UnsupportedChemicalClosure(Exception):
    """Same refusal the powertrain port keeps: no LHV, combustion, exhaust, or fuel-energy inventory."""


def near(actual: float, expected: float, scale: float, limit: float) -> bool:
    return math.isfinite(actual) and math.isfinite(expected) and abs(actual - expected) <= limit * max(1.0, abs(scale))


def battery_constant(voc: float, resistance: float, dc_power_w: float, duration_s: float) -> dict:
    """Low-current Thevenin branch. I>0 discharges. Pdc>0 leaves the terminals."""
    if resistance == 0.0:
        discriminant = voc * voc
        current = dc_power_w / voc
    else:
        discriminant = voc * voc - 4.0 * resistance * dc_power_w
        if discriminant < 0.0:
            raise ValueError("no real current root")
        current = 2.0 * dc_power_w / (voc + math.sqrt(discriminant))
    terminal = voc - current * resistance
    ohmic_w = current * current * resistance
    stored_power_w = voc * current  # -dE/dt
    stored_delta_j = -stored_power_w * duration_s
    dc_net_j = dc_power_w * duration_s
    ohmic_j = ohmic_w * duration_s
    draw_j = dc_net_j if dc_power_w > 0.0 else 0.0
    return_j = -dc_net_j if dc_power_w < 0.0 else 0.0
    return {
        "current_A": current,
        "terminal_V": terminal,
        "ohmic_W": ohmic_w,
        "stored_power_W": stored_power_w,
        "stored_delta_J": stored_delta_j,
        "dc_net_J": dc_net_j,
        "ohmic_J": ohmic_j,
        "draw_J": draw_j,
        "return_J": return_j,
        "closure_J": stored_delta_j + dc_net_j + ohmic_j,
        "draw_minus_return_J": draw_j - return_j,
        "discriminant_V2": discriminant,
    }


def thermal_constant(temperature_k: float, port_power_w: float, capacity_j_per_k: float,
                     conductance_w_per_k: float, boundary_k: float, duration_s: float) -> dict:
    """One node. Port heat is into the node. Environment power is out of the node."""
    if port_power_w < 0.0:
        raise ValueError("negative port heat is an ownership violation; cooling uses the environment port")
    initial_rise = temperature_k - boundary_k
    equilibrium_rise = port_power_w / conductance_w_per_k
    cooling = math.exp(-conductance_w_per_k * duration_s / capacity_j_per_k)
    final_k = boundary_k + equilibrium_rise + (initial_rise - equilibrium_rise) * cooling
    port_j = port_power_w * duration_s
    environment_j = port_power_w * duration_s + capacity_j_per_k * (initial_rise - equilibrium_rise) * (1.0 - cooling)
    capacity_j = capacity_j_per_k * (final_k - temperature_k)
    return {
        "final_K": final_k,
        "port_J": port_j,
        "environment_J": environment_j,
        "capacity_J": capacity_j,
        "closure_J": port_j - environment_j - capacity_j,
    }


def mechanical_residual(energy_j: float, anchor_j: float, ports: dict) -> float:
    """Prototype mechanical ledger. Aexternal is not a term."""
    return (energy_j - anchor_j - ports["drive"] - ports["aero"] - ports["road_tangent"]
            + ports["slip"] + ports["brake"] - ports["steer"] - ports["road_normal"]
            + ports["suspension"] + ports["radial"])


def require_chemical_closure(lhv_j_per_kg) -> None:
    if lhv_j_per_kg is None:
        raise UnsupportedChemicalClosure("LHV/combustion/exhaust/inventory closure missing")
    raise UnsupportedChemicalClosure("numeric LHV is not an admitted chemical closure")


def check(condition: bool, name: str, failures: list[str]) -> None:
    if not condition:
        failures.append(name)


def scenario_positive_power() -> dict:
    step = battery_constant(120.0, 0.05, 1000.0, 2.0)
    return {
        "case": "positive_power",
        "frame": "battery terminals; I>0 discharge; Pdc>0 out of the pack",
        "owner": "BatteryModel stored energy, dcNet, ohmic; draw is the positive part of the same dcNet",
        "step": step,
        "stored_plus_dc_plus_ohmic_closed": near(step["closure_J"], 0.0, step["stored_power_W"], ABS_J),
        "draw_equals_dc_net": near(step["draw_minus_return_J"], step["dc_net_J"], step["dc_net_J"], ABS_J),
        "draw_plus_dc_net_is_double_count": not near(step["draw_J"] + step["dc_net_J"], step["dc_net_J"], step["dc_net_J"], ABS_J),
        "terminal_power_identity_W": step["terminal_V"] * step["current_A"] - 1000.0,
    }


def scenario_regen() -> dict:
    absorption_w = 500.0
    # Assumed reverse driveline: 450 W enters, 50 W is lost, 400 W reaches DC.
    reverse_input_w = 450.0
    reverse_loss_w = 50.0
    duration_s = 2.0
    step = battery_constant(120.0, 0.05, -400.0, duration_s)
    electrical_recovery_j = -step["dc_net_J"]
    mechanical_brake_j = (absorption_w - reverse_input_w) * duration_s
    triple = absorption_w * duration_s + electrical_recovery_j + (-step["stored_delta_J"])
    return {
        "case": "regen",
        "frame": "mechanical absorption is nonnegative power into the driveline; battery Pdc is negative charge",
        "owner": "electricalRecovery is the battery dc return; friction brake is the remainder and is not a second battery credit",
        "step": step,
        "electrical_recovery_J": electrical_recovery_j,
        "reverse_transmission_loss_J": reverse_loss_w * duration_s,
        "allocation_closed": near(absorption_w * duration_s,
                                  mechanical_brake_j + reverse_loss_w * duration_s + electrical_recovery_j,
                                  absorption_w * duration_s, ABS_J),
        "mechanical_brake_J": mechanical_brake_j,
        "brake_remainder_nonnegative": mechanical_brake_j >= 0.0,
        "stored_increases": step["stored_delta_J"] > 0.0,
        "current_charges": step["current_A"] < 0.0,
        "closure_J": step["closure_J"],
        "closed": near(step["closure_J"], 0.0, 400.0, ABS_J),
        "return_equals_minus_dc_net": near(step["return_J"], -step["dc_net_J"], step["dc_net_J"], ABS_J),
        "triple_count_absorption_recovery_and_stored_J": triple,
        "triple_count_detected": not near(triple, 0.0, absorption_w * duration_s, ABS_J),
    }


def scenario_pure_cooling() -> dict:
    hot = thermal_constant(320.0, 0.0, 1000.0, 10.0, 300.0, 5.0)
    cold_boundary = thermal_constant(290.0, 0.0, 1000.0, 10.0, 300.0, 5.0)
    return {
        "case": "pure_cooling",
        "frame": "single thermal node; environment reservoir at boundaryTemperatureK",
        "owner": "environment heat is the only cooling port; port heat stays nonnegative",
        "hot_node": hot,
        "hot_closed": near(hot["closure_J"], 0.0, 1000.0, ABS_J),
        "hot_environment_leaves_node": hot["environment_J"] > 0.0 and hot["capacity_J"] < 0.0,
        "capacity_drop_is_not_a_second_loss": near(hot["environment_J"] + hot["capacity_J"], 0.0, 1000.0, ABS_J),
        "cold_node_environment_can_be_negative": cold_boundary["environment_J"] < 0.0 and near(cold_boundary["closure_J"], 0.0, 1000.0, ABS_J),
    }


def scenario_boundary_work() -> dict:
    ports = {
        "drive": 100.0,
        "aero": -20.0,
        "road_tangent": 0.0,
        "slip": 30.0,
        "brake": 10.0,
        "steer": 5.0,
        "road_normal": 0.0,
        "suspension": 15.0,
        "radial": 5.0,
    }
    delta = (ports["drive"] + ports["aero"] + ports["road_tangent"] - ports["slip"] - ports["brake"]
             + ports["steer"] + ports["road_normal"] - ports["suspension"] - ports["radial"])
    residual = mechanical_residual(delta, 0.0, ports)
    external_as_slip = dict(ports)
    external_as_slip["slip"] += ports["aero"] + ports["steer"] + ports["road_normal"]
    bad = mechanical_residual(delta, 0.0, external_as_slip)
    aexternal = sum(abs(value) for value in ports.values())
    with_monitor = residual - aexternal
    return {
        "case": "boundary_work",
        "frame": "world Z up; body X forward Y left; ledger powers are the prototype mechanical ports",
        "owner": "aero, steer, and road-normal work are external ports; Aexternal is a scale monitor",
        "delta_mechanical_J": delta,
        "residual_J": residual,
        "closed": near(residual, 0.0, 100.0, ABS_J),
        "folding_external_work_into_slip_residual_J": bad,
        "external_fold_detected": not near(bad, 0.0, 100.0, ABS_J),
        "Aexternal_J": aexternal,
        "subtracting_Aexternal_detected": not near(with_monitor, 0.0, aexternal, ABS_J),
    }


def scenario_chain_cancellation() -> dict:
    """One second, multiplier 1. Internal ohmic/source/gear cancel across battery+thermal+wheels."""
    p_wheel = 900.0
    p_gear = 100.0
    p_source = 190.0
    p_ohm = 50.0
    p_shaft = p_wheel + p_gear
    p_dc = p_shaft + p_source
    p_stored = p_dc + p_ohm
    stored_delta = -p_stored
    thermal_ports = p_source + p_gear + p_ohm
    environment = 40.0
    thermal_delta = thermal_ports - environment
    combined = stored_delta + thermal_delta + p_dc + environment - p_source - p_gear
    double_ohm = combined + p_ohm
    multiplier = 0.5
    p_map = p_shaft + 200.0
    scaled_source = multiplier * (p_map - p_shaft)
    scaled_dc = p_shaft + scaled_source
    heat_as_unscaled = p_map - p_shaft
    rotor = 1100.0
    carrier_reaction = -200.0
    relative = rotor + carrier_reaction
    return {
        "case": "chain_cancellation",
        "multiplier_one_dc_W": p_dc,
        "stored_delta_J": stored_delta,
        "thermal_delta_J": thermal_delta,
        "combined_without_second_ohmic_J": combined,
        "combined_closed": near(combined, 0.0, p_stored, ABS_J),
        "second_ohmic_residual_J": double_ohm,
        "second_ohmic_detected": not near(double_ohm, 0.0, p_ohm, ABS_J),
        "scaled_source_W": scaled_source,
        "scaled_dc_W": scaled_dc,
        "unscaled_map_gap_is_not_the_heat_port": not near(heat_as_unscaled, scaled_source, p_map, ABS_W),
        "relative_spin_power_W": relative,
        "rotor_plus_carrier_matches_relative": near(relative, 900.0, 900.0, ABS_W),
        "adding_rotor_carrier_and_relative_detected": not near(rotor + carrier_reaction + relative, relative, relative, ABS_W),
    }


def scenario_ledger_splice() -> dict:
    displacement_m = 10.0
    drive_n = 200.0
    aero_n = -50.0
    brake_n = -30.0
    rolling_n = -10.0
    legacy_work = (drive_n + max(0.0, aero_n)) * displacement_m
    legacy_dissipation = (-brake_n - rolling_n + max(0.0, -aero_n)) * displacement_m
    extended_source = drive_n * displacement_m
    extended_aero = aero_n * displacement_m
    extended_work = extended_source + extended_aero
    extended_dissipation = (-brake_n - rolling_n) * displacement_m
    legacy_change = legacy_work - legacy_dissipation
    extended_change = extended_work - extended_dissipation
    return {
        "case": "legacy_extended_splice",
        "legacy_work_J": legacy_work,
        "extended_work_J": extended_work,
        "same_physical_change_J": legacy_change,
        "books_agree_when_kept_separate": near(legacy_change, extended_change, legacy_change, ABS_J),
        "work_channels_are_not_interchangeable": not near(legacy_work, extended_work, legacy_work, ABS_J),
        "bad_splice_J": legacy_dissipation + extended_work,
    }


def scenario_rwd_backdrive() -> dict:
    shaft_w = -7308.0
    rear_w = -9744.0
    loss = shaft_w - rear_w
    entered = -rear_w
    left = -shaft_w
    return {
        "case": "rwd_backdrive_sign",
        "source": "algebra of the D2 signs quoted from tests/dynamic_fuel_tests.cpp; this command does not run that binary",
        "shaft_W": shaft_w,
        "rear_W": rear_w,
        "loss_W": loss,
        "loss_is_2436": near(loss, 2436.0, 2436.0, ABS_W),
        "backdrive_input_minus_output_is_loss": near(entered - left, loss, loss, ABS_W),
        "loss_nonnegative": loss >= 0.0,
    }


def scenario_chemical() -> dict:
    refused_missing = False
    refused_numeric = False
    try:
        require_chemical_closure(None)
    except UnsupportedChemicalClosure:
        refused_missing = True
    try:
        require_chemical_closure(43.0e6)
    except UnsupportedChemicalClosure:
        refused_numeric = True
    return {
        "case": "chemical_closure",
        "missing_lhv_refused": refused_missing,
        "numeric_lhv_refused": refused_numeric,
        "fuel_rate_unit": "kg/s",
        "heat_from_mdot_times_lhv": "unsupported",
    }


def happy_report() -> dict:
    positive = scenario_positive_power()
    regen = scenario_regen()
    cooling = scenario_pure_cooling()
    boundary = scenario_boundary_work()
    chain = scenario_chain_cancellation()
    splice = scenario_ledger_splice()
    rwd = scenario_rwd_backdrive()
    chemical = scenario_chemical()
    failures: list[str] = []
    check(positive["stored_plus_dc_plus_ohmic_closed"], "positive_closure", failures)
    check(near(positive["terminal_power_identity_W"], 0.0, 1000.0, ABS_W), "positive_terminal", failures)
    check(positive["draw_equals_dc_net"], "draw_partition", failures)
    check(positive["draw_plus_dc_net_is_double_count"], "draw_double_count_guard", failures)
    check(regen["closed"] and regen["allocation_closed"] and regen["brake_remainder_nonnegative"] and regen["stored_increases"] and regen["current_charges"], "regen", failures)
    check(regen["triple_count_detected"], "regen_triple_count_guard", failures)
    check(cooling["hot_closed"] and cooling["hot_environment_leaves_node"] and cooling["capacity_drop_is_not_a_second_loss"], "pure_cooling", failures)
    check(cooling["cold_node_environment_can_be_negative"], "environment_sign", failures)
    check(boundary["closed"] and boundary["external_fold_detected"] and boundary["subtracting_Aexternal_detected"], "boundary_work", failures)
    check(chain["combined_closed"] and chain["second_ohmic_detected"], "chain", failures)
    check(chain["unscaled_map_gap_is_not_the_heat_port"], "source_multiplier", failures)
    check(chain["rotor_plus_carrier_matches_relative"] and chain["adding_rotor_carrier_and_relative_detected"], "carrier_partition", failures)
    check(splice["books_agree_when_kept_separate"] and splice["work_channels_are_not_interchangeable"], "ledger_splice", failures)
    check(rwd["loss_is_2436"] and rwd["backdrive_input_minus_output_is_loss"] and rwd["loss_nonnegative"], "rwd_backdrive", failures)
    check(chemical["missing_lhv_refused"] and chemical["numeric_lhv_refused"], "chemical_refusal", failures)
    return {
        "oracle": ORACLE_ID,
        "mode": "happy",
        "result": "pass" if not failures else "fail",
        "failures": failures,
        "cases": [positive, regen, cooling, boundary, chain, splice, rwd, chemical],
    }


def failure_report() -> dict:
    chain = scenario_chain_cancellation()
    invented_heat_w = 0.001 * 43.0e6 - 20000.0
    refused = scenario_chemical()
    detected = {
        "second_ohmic": chain["second_ohmic_detected"],
        "invented_lhv_not_admitted": refused["numeric_lhv_refused"],
        "missing_lhv_not_admitted": refused["missing_lhv_refused"],
    }
    missed = [name for name, fired in detected.items() if not fired]
    return {
        "oracle": ORACLE_ID,
        "mode": "failure",
        "result": "detected" if not missed else "missed",
        "missed": missed,
        "injected_second_ohmic_residual_J": chain["second_ohmic_residual_J"],
        "injected_lhv_J_per_kg": 43.0e6,
        "injected_chemical_heat_W": invented_heat_w,
        "chemical_status": "unsupported",
        "note": "These injected values are faults to be detected. They are not a fuel or electrochemistry model.",
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in {"happy", "failure"}:
        print("usage: python3 tools/issue-44-energy-boundary-oracle.py happy|failure", file=sys.stderr)
        return 1
    if argv[1] == "happy":
        report = happy_report()
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["result"] == "pass" else 1
    report = failure_report()
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["result"] != "detected":
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
