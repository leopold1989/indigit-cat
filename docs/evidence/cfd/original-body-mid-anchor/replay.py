"""Recompute the published row from the archived OpenFOAM loads."""
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent


def read_means(name, first, last, records):
    rows = [line.split() for line in (ROOT / "sources" / name).read_text().splitlines()
            if line.strip() and not line.startswith("#")]
    if [int(row[0]) for row in rows] != list(range(1, records + 1)):
        raise ValueError(f"Unexpected iteration history in {name}")
    return [math.fsum(float(row[col]) for row in rows[first - 1:last]) / (last - first + 1)
            for col in (1, 2, 3)]


def main():
    meta = json.loads((ROOT / "manifest.json").read_bytes())
    for item in meta["sources"]:
        path = ROOT / "sources" / item["name"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {path.name}")
    window = meta["window"]
    forces = read_means("force.dat", **window)
    moments = read_means("moment.dat", **window)
    u, beta, h = meta["speed_m_s"], meta["yaw_deg"], meta["clearance_m"]
    q_area = 0.5 * meta["rho_kg_m3"] * u**2 * meta["area_m2"]
    coefficients = ([value / q_area for value in forces] +
                    [value / (q_area * meta["length_m"]) for value in moments])
    for actual, expected in zip(coefficients, meta["formal_iteration_means"], strict=True):
        if not math.isclose(actual, expected, rel_tol=0, abs_tol=1e-15):
            raise ValueError("Coefficient differs from the archived formal report")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow("U_m_s yaw_deg clearance_m Cx Cy Cz CMx CMy CMz Fx_N Fy_N Fz_N Mx_Q_Nm My_Q_Nm Mz_Q_Nm".split())
    writer.writerow([u, beta, h, *coefficients, *forces, *moments])


if __name__ == "__main__":
    main()
