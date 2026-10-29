"""Compare SPEC002's frozen CPU experiment with three CUDA devices in float64.

Run through run-gpu-validation.sh in the documented, existing remote environment.
The local standard-library tests do not import PyTorch or pretend to test CUDA.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from itertools import product
import json
import math
from pathlib import Path
import platform
from typing import TYPE_CHECKING, Final

from calculate import read_cycle, sha256

if TYPE_CHECKING:
    from torch import Tensor

TOLERANCE: Final = 1e-10
GRID_FIELDS: Final = (
    "drag_N", "rolling_N", "tractive_demand_N", "wheel_power_W",
    "total_wheel_torque_Nm", "no_slip_wheel_speed_radps", "front_load_N",
    "rear_load_N", "rwd_mu_limit_N",
)
ENERGY_FIELDS: Final = ("positive_J", "negative_J", "rolling_J", "aero_J")


class VerificationFailure(RuntimeError):
    """An identified input, runtime or numerical verification failure."""


@dataclass(frozen=True, slots=True)
class QuadratureNode:
    speed: float
    constant_force: float
    weight_s: float


@dataclass(frozen=True, slots=True)
class Check:
    label: str
    values: int
    max_normalized_error: float
    passed: bool


def compare(label: str, expected: list[float], actual: list[float]) -> Check:
    """Use the frozen tolerance and a one-SI-unit floor for each named quantity."""
    if len(expected) != len(actual) or not expected:
        raise VerificationFailure(f"{label}: missing values or shape mismatch")
    if not all(math.isfinite(value) for value in expected + actual):
        raise VerificationFailure(f"{label}: nonfinite value")
    error = max(abs(value - reference) / max(abs(reference), 1.0) for reference, value in zip(expected, actual))
    return Check(label, len(expected), error, error <= TOLERANCE)


def require_hash(path: Path, expected: str) -> None:
    if sha256(path) != expected:
        raise VerificationFailure(f"Checksum mismatch: {path}")


def interval_nodes(
    v0: float, v1: float, duration: float, mass: float, rolling: float, drag: float
) -> list[QuadratureNode]:
    """Two-point Gauss integration of cubic power, split at an internal zero."""
    acceleration = (v1 - v0) / duration
    constant = mass * acceleration + rolling
    boundaries = [0.0, duration]
    if drag > 0.0 and constant < 0.0 and acceleration != 0.0:
        crossing = (math.sqrt(-constant / drag) - v0) / acceleration
        if 0.0 < crossing < duration:
            boundaries.insert(1, crossing)
    nodes = []
    for left, right in zip(boundaries, boundaries[1:]):
        midpoint, half_width = (left + right) / 2.0, (right - left) / 2.0
        for sign in (-1.0, 1.0):
            speed = v0 + acceleration * (midpoint + sign * half_width / math.sqrt(3.0))
            nodes.append(QuadratureNode(speed, constant, half_width))
    return nodes


def run() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--cpu-results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    manifest = json.loads((base / "gpu-bundle-manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["files"].items():
        path = (base / name).resolve()
        if not path.is_relative_to(base):
            raise VerificationFailure(f"Manifest path outside bundle: {name}")
        require_hash(path, digest)
    source = json.loads((base / "inputs.json").read_text(encoding="utf-8"))
    baseline = json.loads((base / "run-001/results.json").read_text(encoding="utf-8"))
    fresh = json.loads((args.cpu_results / "results.json").read_text(encoding="utf-8"))
    for record in (baseline, fresh):
        require_hash(base / "inputs.json", record["inputs_sha256"])
        require_hash(base / "calculate.py", record["calculator_sha256"])
    require_hash(base / "run-001/demand-grid.csv", baseline["grid"]["sha256"])
    require_hash(args.cpu_results / "demand-grid.csv", fresh["grid"]["sha256"])
    with (base / "run-001/demand-grid.csv").open(encoding="utf-8", newline="") as stream:
        old_rows = list(csv.DictReader(stream))
    with (args.cpu_results / "demand-grid.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    sweep = source["sweep"]
    cases = list(product(sweep["cda_m2"], sweep["rolling_coefficient"], sweep["speed_mps"], sweep["acceleration_mps2"]))
    columns = ("cda_m2", "crr", "speed_mps", "acceleration_mps2")
    if len(cases) != 135 or any([tuple(float(row[key]) for key in columns) for row in table] != cases for table in (old_rows, rows)):
        raise VerificationFailure("Expected the frozen 135 design cases in their original order")
    checks = [compare("CPU/archive/" + key, [float(row[key]) for row in old_rows], [float(row[key]) for row in rows]) for key in GRID_FIELDS]
    for old, new in zip(baseline["cycles"], fresh["cycles"], strict=True):
        if old["name"] != new["name"]:
            raise VerificationFailure("CPU cycle identities differ")
        for key in (*ENERGY_FIELDS, "distance_m", "endpoint_delta_ke_J"):
            checks.append(compare(f"CPU/archive/{old['name']}/{key}", [old[key]], [new[key]]))
    if source["check_policy"]["normalized_tolerance"] != TOLERANCE:
        raise VerificationFailure("Tolerance differs from the frozen experiment")
    if not all(check.passed for check in checks):
        raise VerificationFailure(f"CPU differs from archive: {checks}")
    p = {name: item["value"] for name, item in source["parameters"].items()}
    mass, gravity, radius = p["mass_kg"], p["gravity_mps2"], p["effective_radius_m"]
    rolling = mass * gravity * p["rolling_coefficient"]
    drag = 0.5 * p["air_density_kgpm3"] * p["cda_m2"]
    cycle_nodes = []
    for entry in source["cycles"]:
        points = read_cycle(args.sources / entry["filename"], entry["sha256"])
        nodes = [node for (t0, v0), (t1, v1) in zip(points, points[1:]) for node in interval_nodes(v0, v1, t1 - t0, mass, rolling, drag)]
        cycle_nodes.append((entry["name"], nodes))

    import torch

    runtime = json.loads((base / "gpu-runtime.json").read_text(encoding="utf-8"))
    if torch.__version__ != runtime["torch"] or torch.version.cuda != runtime["cuda"] or platform.python_version() != runtime["python"]:
        raise VerificationFailure("Runtime differs from the documented remote environment")
    if not torch.cuda.is_available() or torch.cuda.device_count() != runtime["gpu_count"]:
        raise VerificationFailure("Expected three visible CUDA devices; no CPU fallback is allowed")
    devices = []
    for index in range(runtime["gpu_count"]):
        device = torch.device("cuda", index)

        def tensor(values: list[list[float]] | list[float]) -> Tensor:
            return torch.tensor(values, dtype=torch.float64, device=device)

        cda, crr, velocity, acceleration = tensor([list(case) for case in cases]).unbind(dim=1)
        aero = 0.5 * p["air_density_kgpm3"] * cda * velocity.square()
        resistance = mass * gravity * crr
        demand = mass * acceleration + resistance + aero
        transfer = (mass * acceleration + aero) * p["cg_height_m"] / p["wheelbase_m"]
        front = mass * gravity * p["front_static_fraction"] - transfer
        rear = mass * gravity * (1.0 - p["front_static_fraction"]) + transfer
        calculated = (aero, resistance, demand, demand * velocity, demand * radius, velocity / radius, front, rear, p["tire_mu"] * rear)
        device_checks = []
        for key, values in zip(GRID_FIELDS, calculated, strict=True):
            device_checks.append(compare(f"GPU{index}/grid/{key}", [float(row[key]) for row in rows], values.tolist()))
        feasible = ((front > 0.0) & (rear > 0.0) & (demand <= p["tire_mu"] * rear)).tolist()
        if any(row["rwd_traction_feasible_only"] not in ("True", "False") for row in rows):
            raise VerificationFailure("Invalid CPU traction flag")
        expected_flags = [row["rwd_traction_feasible_only"] == "True" for row in rows]
        device_checks.append(compare(f"GPU{index}/grid/traction_flags", [float(value) for value in expected_flags], [float(value) for value in feasible]))
        energies = []
        for name, nodes in cycle_nodes:
            speeds, constants, weights = tensor([[node.speed, node.constant_force, node.weight_s] for node in nodes]).unbind(dim=1)
            work = (constants + drag * speeds.square()) * speeds * weights
            values = (work.clamp(min=0.0).sum(), work.clamp(max=0.0).sum(), (rolling * speeds * weights).sum(), (drag * speeds.pow(3) * weights).sum())
            actual = {key: value.item() for key, value in zip(ENERGY_FIELDS, values, strict=True)}
            expected = next(cycle for cycle in fresh["cycles"] if cycle["name"] == name)
            for key in ENERGY_FIELDS:
                device_checks.append(compare(f"GPU{index}/{name}/{key}", [expected[key]], [actual[key]]))
            residual = actual["positive_J"] + actual["negative_J"] - actual["rolling_J"] - actual["aero_J"] - expected["endpoint_delta_ke_J"]
            scale = max(abs(actual["positive_J"]), abs(actual["negative_J"]), 1.0)
            device_checks.append(compare(f"GPU{index}/{name}/normalized_budget", [0.0], [residual / scale]))
            energies.append({"name": name, **actual, "budget_residual_J": residual})
        torch.cuda.synchronize(index)
        checks.extend(device_checks)
        props = torch.cuda.get_device_properties(index)
        devices.append({"index": index, "name": props.name, "memory_bytes": props.total_memory, "grid_rows": len(cases), "cycles": energies, "max_normalized_error": max(check.max_normalized_error for check in device_checks)})
        print(f"GPU {index}: {props.name}; max normalized error={devices[-1]['max_normalized_error']:.6g}", flush=True)
    passed = all(check.passed for check in checks)
    result = {
        "experiment_id": source["experiment_id"], "execution": "completed",
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "inputs_sha256": sha256(base / "inputs.json"),
        "bundle_manifest_sha256": sha256(base / "gpu-bundle-manifest.json"),
        "runtime": {"python": platform.python_version(), "torch": torch.__version__, "cuda": torch.version.cuda, "dtype": "float64"},
        "devices": devices, "checks": [asdict(check) for check in checks],
        "numerical_comparison": "passed" if passed else "failed",
        "normalized_tolerance": TOLERANCE,
        "physical_scale_floor": "1 SI unit per named quantity; budget normalized before comparison",
        "quadrature": "CPU prepares sign splits and two-point Gauss nodes; CUDA evaluates cubic power and reductions",
        "scientific_status": "not_validated", "independent_scientific_review": "not_completed",
        "scope": "Arithmetic consistency for assumed design, not CFD, neural inference, performance benchmark or vehicle validation",
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print("SPEC002_GPU_COMPARE_PASS" if passed else "SPEC002_GPU_COMPARE_FAIL", flush=True)
    print(f"REPORT={args.output}", flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(run())
