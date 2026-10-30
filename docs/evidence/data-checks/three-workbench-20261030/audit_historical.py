"""Read-only independent audit of the historical assumed extended ICE CSVs.

Python standard library only. This does not invoke the C++ solver, validate a
real vehicle, infer CFD, or certify the native GUI. Output is a new JSON file.
Usage:
  python -B audit_historical.py OLD_EVIDENCE --output audit.json
  python -B audit_historical.py AUDIT_EVIDENCE --run extended-30s-single --output long.json
"""
import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path


DEFAULT_RUNS = ["baseline-ab", "baseline-repeat", "baseline-swap",
                "desktop-run1", "desktop-run2", "desktop-fixed"]
RELATIVE_IDENTITY_TOLERANCE = 1e-9
TIME_TOLERANCE_S = 1e-12


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(line for line in stream if not line.startswith("#"))
        fields = next(reader)
        if len(fields) != len(set(fields)):
            raise ValueError(f"duplicate CSV column: {path}")
        rows = []
        for line, values in enumerate(reader, 2):
            if len(values) != len(fields) or any(not v.strip() for v in values):
                raise ValueError(f"missing/extra CSV field: {path}:{line}")
            row = dict(zip(fields, map(float, values)))
            if not all(map(math.isfinite, row.values())):
                raise ValueError(f"non-finite CSV field: {path}:{line}")
            rows.append(row)
    if not rows:
        raise ValueError(f"empty CSV: {path}")
    return rows


def audit_side(directory, side, comparison):
    csv_path = directory / f"{side}.csv"
    manifest_path = directory / f"{side}.csv.manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["model"] == "extended", "audit supports historical extended only"
    options = dict(manifest["options"])
    assert len(options) == len(manifest["options"]), "duplicate manifest option"
    assert options["--powertrain"] == "combustion"
    assert float(options.get("--road-grade", 0)) == 0, "flat-road oracle only"
    assert float(options["--steer-rad"]) == float(options["--crosswind"]) == 0
    assert float(options["--initial-speed"]) == 0, "energy identity assumes rest start"
    assert "--aeromap" not in options, "mapped aero is a different contract"
    assert sha(csv_path) == manifest["csv_sha256"]
    if comparison:
        assert sha(csv_path) == comparison[side]["csv_sha256"]
        assert sha(manifest_path) == comparison[side]["manifest_sha256"]
    rows = load_rows(csv_path)
    mass = float(options["--mass-kg"]) + float(options["--payload"])
    radius = float(options["--wheel-radius-m"])
    inertia = float(options["--wheel-inertia-kg-m2"])
    cda = float(options["--drag-area-m2"]) + float(options["--roof-drag-area-m2"])
    height = float(options["--cg-height-m"])
    wheelbase = float(options["--wheelbase-m"])
    front_fraction = float(options["--front-static-load-fraction"])
    duration = float(options["--duration"])
    step = float(options["--step-s"])
    assert rows[0]["time_s"] == 0 and rows[-1]["time_s"] == duration
    assert len(rows) == math.ceil(duration / step) + 1
    errors, failures = {}, {}

    def check(name, actual, expected):
        error = abs(actual - expected)
        errors[name] = max(errors.get(name, 0), error)
        tolerance = TIME_TOLERANCE_S if name == "time_grid_s" else RELATIVE_IDENTITY_TOLERANCE * max(1, abs(expected))
        if error > tolerance:
            failures[name] = failures.get(name, 0) + 1

    for index, row in enumerate(rows):
        speed = row["speed_x_m_s"]
        wf, wr = row["front_wheel_rad_s"], row["rear_wheel_rad_s"]
        contact = row["front_force_x_N"] + row["rear_force_x_N"]
        check("time_grid_s", row["time_s"], min(index * step, duration))
        check("relative_air_m_s", row["relative_air_m_s"], speed - float(options["--wind"]))
        check("aero_N", row["aero_x_N"], -.5 * row["density_kg_m3"] * cda * row["relative_air_m_s"] * abs(row["relative_air_m_s"]))
        check("contact_sum_N", row["contact_x_N"], contact)
        check("newton_N", mass * row["acceleration_x_m_s2"], contact + row["aero_x_N"] + row["domain_reaction_N"])
        check("normal_sum_N", row["front_normal_z_N"] + row["rear_normal_z_N"], mass * 9.80665)
        check("load_transfer_N", row["front_normal_z_N"], front_fraction * mass * 9.80665 - height / wheelbase * contact)
        check("body_kinetic_J", row["body_kinetic_J"], .5 * mass * speed ** 2)
        check("wheel_kinetic_J", row["wheel_kinetic_J"], .5 * inertia * (wf ** 2 + wr ** 2))
        check("power_axles_W", row["wheel_source_W"], row["front_drive_Nm"] * wf + row["rear_drive_Nm"] * wr)
        check("power_shaft_W", row["wheel_source_W"], row["shaft_Nm"] * row["shaft_rad_s"])
        gearing = float(options[f'--gear-ratio-{int(row["gear"])}']) * float(options["--final-drive-ratio"])
        split = row["front_drive_torque_fraction"]
        check("shaft_speed_rad_s", row["shaft_rad_s"], gearing * (split * wf + (1 - split) * wr))
        energy_residual = row["body_kinetic_J"] + row["wheel_kinetic_J"] - row["source_work_J"] - row["aero_work_J"] + row["slip_J"] + row["brake_J"] + row["rolling_J"] + row["engine_brake_J"]
        check("energy_residual_recomputed_J", row["mechanical_residual_J"], energy_residual)
        for axle, omega in [("front", wf), ("rear", wr)]:
            check(axle + "_slip_power_W", row[axle + "_slip_W"], (radius * omega - speed) * row[axle + "_force_x_N"])
            check(axle + "_wheel_load_N", row[axle + "_left_normal_z_N"] + row[axle + "_right_normal_z_N"], row[axle + "_normal_z_N"])
            assert row[axle + "_normal_z_N"] > 0
            assert row[axle + "_slip_W"] >= -1e-12
            assert abs(row[axle + "_force_x_N"]) <= row[axle + "_mu"] * row[axle + "_normal_z_N"] + 1e-9
    times = [row["time_s"] for row in rows]
    assert all(b > a for a, b in zip(times, times[1:]))
    events = [{"time_s": r["time_s"], "gear": int(r["gear"]), "shift_phase": int(r["shift_phase"])}
              for p, r in zip(rows, rows[1:]) if (r["gear"], r["shift_phase"]) != (p["gear"], p["shift_phase"])]
    trap_x = sum(.5 * (b["time_s"] - a["time_s"]) * (b["speed_x_m_s"] + a["speed_x_m_s"]) for a, b in zip(rows, rows[1:]))
    trap_v = sum(.5 * (b["time_s"] - a["time_s"]) * (b["acceleration_x_m_s2"] + a["acceleration_x_m_s2"]) for a, b in zip(rows, rows[1:]))
    last = rows[-1]
    milestones = [rows[round(t / step)] for t in [0, 1, 2, 3, 4, 5, 10, 15, 20, 25, 30] if t <= duration]
    result = {
        "csv_sha256": sha(csv_path), "manifest_sha256": sha(manifest_path),
        "model_version": manifest["model_version"], "samples": len(rows),
        "hash_checks": "pass", "all_numeric_finite": True,
        "identity_failures": failures, "max_abs_identity_errors": errors,
        "events": events,
        "max_abs_mechanical_residual_J": max(abs(r["mechanical_residual_J"]) for r in rows),
        "max_abs_thermal_residual_J": max(abs(r["thermal_residual_J"]) for r in rows),
        "independent_trapezoid_position_error_m": trap_x - last["position_x_m"],
        "independent_trapezoid_speed_error_m_s": trap_v - last["speed_x_m_s"],
        "quadrature_note": "Post-hoc trapezoid is a diagnostic, not the DP54 internal quadrature; discontinuities are not resolved by endpoint samples.",
        "max_rear_slip_ratio": max(r["rear_slip_ratio"] for r in rows),
        "milestones": [{k: r[k] for k in ["time_s", "position_x_m", "speed_x_m_s", "acceleration_x_m_s2", "gear", "shift_phase", "wheel_source_W", "aero_x_N"]} for r in milestones],
        "endpoint": {k: last[k] for k in ["time_s", "position_x_m", "speed_x_m_s", "acceleration_x_m_s2", "source_work_J", "aero_work_J", "slip_J", "rolling_J", "body_kinetic_J", "wheel_kinetic_J"]},
    }
    options.pop("--drag-area-m2")
    return result, options, times


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--run", action="append", dest="runs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output exists; choose a new evidence filename")
    report = {
        "scope": "Independent historical algebra/time/identity audit; not native replay or scientific validation",
        "source_root": str(args.root.resolve()), "python": sys.version,
        "script_sha256": sha(Path(__file__)),
        "tolerances": {"algebra_relative_with_unit_floor": RELATIVE_IDENTITY_TOLERANCE, "time_s": TIME_TOLERANCE_S},
        "runs": {},
    }
    failed = False
    for run in args.runs or DEFAULT_RUNS:
        directory = args.root / run
        comparison_path = directory / "comparison.json"
        comparison = json.loads(comparison_path.read_text(encoding="utf-8")) if comparison_path.exists() else None
        result, common, common_times = {"sides": {}}, None, None
        if comparison:
            assert sha(directory / "comparison.html") == comparison["report_sha256"]
            assert comparison["scientific_validation"] == "unvalidated"
            result.update({"comparison_sha256": sha(comparison_path), "generation": comparison["generation"], "execution_status": comparison["execution_status"], "scientific_validation": comparison["scientific_validation"]})
        else:
            result["record_kind"] = "separate_single_vehicle_runs; no paired atomicity claim"
        for side in ["A", "B"]:
            side_result, options, times = audit_side(directory, side, comparison)
            result["sides"][side] = side_result
            if common is not None:
                assert common == options and common_times == times
            common, common_times = options, times
            failed = failed or bool(side_result["identity_failures"])
        result["common_options_equal_except_cda"] = True
        result["delta_end_A_minus_B"] = {k: result["sides"]["A"]["endpoint"][k] - result["sides"]["B"]["endpoint"][k] for k in ["speed_x_m_s", "position_x_m"]}
        report["runs"][run] = result
    if "baseline-ab" in report["runs"]:
        relations = {}
        for run in ["baseline-repeat", "desktop-run1", "desktop-run2", "desktop-fixed", "baseline-swap"]:
            if run not in report["runs"]:
                continue
            relations[run] = {}
            for side in ["A", "B"]:
                reference_side = ("B" if side == "A" else "A") if run == "baseline-swap" else side
                equal = report["runs"][run]["sides"][side]["csv_sha256"] == report["runs"]["baseline-ab"]["sides"][reference_side]["csv_sha256"]
                relations[run][side] = equal
                failed = failed or not equal
        report["csv_identity_relations"] = relations
    report["status"] = "fail" if failed else "pass_with_scientific_validation_unvalidated"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"status": report["status"], "output": str(args.output), "runs": len(report["runs"])}, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
