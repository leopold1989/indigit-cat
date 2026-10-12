#!/usr/bin/env python3
"""Re-check data/baseline/*.params EPA-sourced values against car-data/epa/vehicles.csv.

Exit 0 only if the archived CSV hash matches and every EPA-derived value
recomputes from the cited row. This checks transcription, not model validity.
"""
import csv
import hashlib
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "car-data" / "epa" / "vehicles.csv"
EXPECTED_SHA = "33e3caeb63f7161b4d46036b6d3cb48f50d4497e23cdb3d0b2f7ec15b7ac770a"
MILE_M = 1609.344
KWH_J = 3.6e6


def load_params(path):
    rows = {}
    table = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        if line.startswith("name\t"):
            table = True
            continue
        if table and line:
            name, value, unit, prov, source = line.split("\t")
            rows[name] = (value, unit, prov, source)
    return rows


def main():
    errors = []
    sha = hashlib.sha256(CSV.read_bytes()).hexdigest()
    if sha != EXPECTED_SHA:
        errors.append(f"vehicles.csv sha256 {sha} != {EXPECTED_SHA}")
    with CSV.open(encoding="utf-8", errors="strict", newline="") as f:
        epa = {r["id"]: r for r in csv.DictReader(f)}

    def num(params, name):
        return float(params[name][0])

    def close(name, got, want):
        if not math.isclose(got, want, rel_tol=1e-9):
            errors.append(f"{name}: {got} != {want}")

    def text(name, got, want):
        if got != want:
            errors.append(f"{name}: {got!r} != {want!r}")

    t = load_params(ROOT / "data/baseline/tesla-model3-rwd-2024-us.params")
    r = epa["47909"]
    text("tesla.year/model", (r["year"], r["make"], r["model"]), ("2024", "Tesla", "Model 3 RWD"))
    text("tesla.drive", t["drive"][0], r["drive"])
    text("tesla.transmission", t["transmission"][0], r["trany"])
    text("tesla.motor_description", t["motor_description"][0], r["evMotor"])
    if not r["evMotor"].startswith("192 kW"):
        errors.append(f"tesla evMotor {r['evMotor']!r} does not start with 192 kW")
    close("tesla.epa_motor_label_power", num(t, "epa_motor_label_power"), 192e3)
    close("tesla.epa_combined_consumption", num(t, "epa_combined_consumption"),
          float(r["combE"]) * KWH_J / (100 * MILE_M))
    close("tesla.epa_range", num(t, "epa_range"), float(r["range"]) * MILE_M)

    b = load_params(ROOT / "data/baseline/bmw-330i-sedan-rwd-2024-us.params")
    r = epa["46656"]
    text("bmw.year/model", (r["year"], r["make"], r["model"]), ("2024", "BMW", "330i Sedan"))
    text("bmw.drive", b["drive"][0], r["drive"])
    text("bmw.transmission", b["transmission"][0], r["trany"])
    close("bmw.gear_count", num(b, "gear_count"), float(r["trany"].split("(S")[1].rstrip(")")))
    close("bmw.engine_displacement", num(b, "engine_displacement"), float(r["displ"]) * 1e-3)
    close("bmw.cylinders", num(b, "cylinders"), float(r["cylinders"]))
    text("bmw.turbocharged", b["turbocharged"][0], "yes" if r["tCharger"] == "T" else "no")
    text("bmw.fuel", b["fuel"][0], r["fuelType"])

    for e in errors:
        print("MISMATCH", e)
    print("EPA baseline transcription:", "OK" if not errors else f"{len(errors)} mismatch(es)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
