"""Prepare, execute and collect real OpenFOAM fields without science admission."""
import csv
import json
import math
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile

from .common import Package, PLATFORM, digest, finite
from .cfd_mesh import block_faces, make_case, mesh_description

NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
DISTRO = "Ubuntu-22.04"


def numbers(text):
    if re.sub(NUMBER, "", text).translate(str.maketrans("", "", "()\n\r\t ")):
        raise ValueError("invalid numeric field text")
    values = [float(v) for v in re.findall(NUMBER, text)]
    finite(values)
    return values


def parse_forces(path):
    path = Path(path)
    if path.stat().st_size > 32*1024*1024:
        raise ValueError("force history too large")
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        values = numbers(line)
        if len(values) != 19:
            raise ValueError("legacy force record needs all pressure/viscous/porous wrench terms")
        rows.append([values[0], *(sum(values[1+3*j+i] for j in range(3)) for i in range(3)),
                     *(sum(values[10+3*j+i] for j in range(3)) for i in range(3))])
    validate_history(rows)
    return rows


def validate_history(rows):
    if not rows or any(b[0] <= a[0] for a,b in zip(rows, rows[1:])):
        raise ValueError("empty or nonmonotone load history")


def component_history(path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        values = numbers(line)
        if len(values) not in (10,13):
            raise ValueError("component force/moment record width mismatch")
        total = [sum(values[start+i] for start in range(4,len(values),3)) for i in range(3)]
        if any(abs(a-b) > 1e-8*max(abs(a),abs(b),1.) for a,b in zip(values[1:4],total)):
            raise ValueError("total and component loads inconsistent")
        rows.append(values[:4])
    validate_history(rows)
    return rows


def read_internal_field(path, width, count):
    path = Path(path)
    if path.stat().st_size > 128*1024*1024 or count > 200000 or width not in (1,3):
        raise ValueError("field resource/shape limit")
    text = path.read_text(encoding="ascii")
    match = re.search(r"\binternalField\s+nonuniform\s+List<(scalar|vector)>\s+(\d+)\s*\((.*?)\)\s*;", text, re.S)
    if match:
        if int(match[2]) != count or match[1] != ("scalar" if width == 1 else "vector"):
            raise ValueError("field count/type mismatch")
        vals = numbers(match[3])
        if len(vals) != count*width:
            raise ValueError("field length mismatch")
    else:
        match = re.search(r"\binternalField\s+uniform\s+([^;]+);", text)
        if not match:
            raise ValueError("missing readable internal field")
        vals = numbers(match[1])
        if len(vals) != width:
            raise ValueError("uniform field width mismatch")
        vals *= count
    return vals if width == 1 else [tuple(vals[i:i+width]) for i in range(0,len(vals),width)]


def cases():
    result = []
    for body in (1.2,1.):
        for speed in (10.,20.):
            for beta in (0.,5.):
                for height in (.15,.25):
                    result.append((f"H{body:g}-V{speed:g}-B{beta:g}-h{height:g}-m1.5", speed,beta,height,body,1.5))
    for factor in (1.,2.):
        result.append((f"H1.2-V20-B5-h0.15-m{factor:g}",20.,5.,.15,1.2,factor))
    return result


def prepare_cases(out):
    root = Path(out)
    root.mkdir(parents=True, exist_ok=False)
    for name,*params in cases():
        make_case(root/name, *params)
    with (root/"campaign.json").open("x", encoding="utf-8") as stream:
        json.dump({"schema": "REQ033-C-1", "cases": [row[0] for row in cases()],
                   "expected_conditions": 16, "additional_grid_levels": 2,
                   "scientific_state": "unvalidated"}, stream, indent=2)
    return {"execution": "prepared_only", "cases": 18, "path": str(root)}


def wsl_path(path):
    return subprocess.run(["wsl", "-d", DISTRO, "--exec", "/usr/bin/wslpath", "-a", str(Path(path).resolve())],
                          capture_output=True, check=True, timeout=20).stdout.decode("utf-8").strip()


def run_cases(root, only=None):
    root = Path(root)
    allowed = [row[0] for row in cases()]
    if only is not None and only not in allowed:
        raise ValueError("unknown case identifier")
    helper = wsl_path(Path(__file__).with_name("cfd_run.py"))
    results = []
    for name in allowed if only is None else [only]:
        case = root/name
        if (case/"receipt.json").exists():
            # Re-entry is read-only for completed cases; failed runs are never overwritten.
            collect_case(case)
            results.append({"case": name, "status": "existing_verified"})
            continue
        command = ["wsl", "-d", DISTRO, "--exec", "/usr/bin/python3", helper, wsl_path(case)]
        subprocess.run(command, check=True, timeout=1860)
        collect_case(case)
        results.append({"case": name, "status": "computed"})
        print(json.dumps(results[-1]), flush=True)
    return {"execution": "computed", "results": results}


def collect_case(root):
    root = Path(root)
    if not (root/"receipt.json").is_file():
        raise ValueError("missing solver receipt")
    receipt = json.loads((root/"receipt.json").read_text(encoding="utf-8"))
    if receipt.get("status") != "complete" or receipt.get("openfoam_package") != "1912.200626-1":
        raise ValueError("failed or wrong-version solver receipt")
    if [r["name"] for r in receipt["steps"]] != ["blockMesh","checkMesh","simpleFoam","postProcess"] or any(r["exit"] != 0 for r in receipt["steps"]):
        raise ValueError("incomplete or unordered solver steps")
    for p in root.rglob("*"):
        if p.is_symlink():
            raise ValueError("case links forbidden")
    actual = {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*")
              if p.is_file() and p.name != "receipt.json"}
    if actual != receipt["output_sha256"]:
        raise ValueError("case output checksum mismatch")
    if any(actual.get(name) != value for name,value in receipt["input_sha256"].items()):
        raise ValueError("case inputs changed during solve")
    # Bind the receipt to the frozen matrix, not just to its own claimed inputs.
    # Regeneration checks every dictionary and initial field as well as case.json.
    expected = next((row for row in cases() if row[0] == root.name), None)
    if expected is None:
        raise ValueError("unknown frozen case identifier")
    with tempfile.TemporaryDirectory(prefix="req033-input-check-") as td:
        frozen = Path(td)/root.name
        config = make_case(frozen, *expected[1:])
        expected_inputs = {p.relative_to(frozen).as_posix(): digest(p)
                           for p in frozen.rglob("*") if p.is_file()}
    if receipt["input_sha256"] != expected_inputs:
        raise ValueError("receipt inputs do not match frozen case dictionaries")
    if "Mesh OK" not in (root/"log.checkMesh").read_text(encoding="utf-8"):
        raise ValueError("checkMesh failed")
    force_root = root/"postProcessing/forces/0"
    if (force_root/"forces.dat").exists():
        loads = parse_forces(force_root/"forces.dat")
    else:
        force = component_history(force_root/"force.dat")
        moment = component_history(force_root/"moment.dat")
        if len(force) != len(moment) or any(a[0] != b[0] for a,b in zip(force,moment)):
            raise ValueError("force/moment time axis mismatch")
        loads = [[*f,*m[1:]] for f,m in zip(force,moment)]
    if len(loads) != 1000 or loads[-1][0] != 1000.:
        raise ValueError("iteration budget incomplete")
    field_dir = root/"1000"
    centers = read_internal_field(field_dir/"C", 3, config["cells"])
    velocity = read_internal_field(field_dir/"U", 3, config["cells"])
    pressure = read_internal_field(field_dir/"p", 1, config["cells"])
    kinetic = read_internal_field(field_dir/"k", 1, config["cells"])
    omega = read_internal_field(field_dir/"omega", 1, config["cells"])
    if min(kinetic) < 0 or min(omega) <= 0:
        raise ValueError("invalid turbulence field")
    max_speed = max(math.sqrt(sum(a*a for a in v)) for v in velocity)
    if max_speed > 10*config["speed_mps"]:
        raise ValueError("velocity divergence guard exceeded")
    tail = loads[-100:]
    means = [statistics.fmean(row[i] for row in tail) for i in range(1,7)]
    deviations = [statistics.pstdev(row[i] for row in tail) for i in range(1,7)]
    drift = [statistics.fmean(row[i] for row in tail[50:])-statistics.fmean(row[i] for row in tail[:50]) for i in range(1,7)]
    force_scale = .5*config["rho_kgpm3"]*config["speed_mps"]**2*config["Sref_m2"]
    scales = [force_scale]*3+[force_scale*config["Lref_m"]]*3
    coefficients = [v/s for v,s in zip(means,scales)]
    log = (root/"log.simpleFoam").read_text(encoding="utf-8")
    residuals = {}
    for match in re.finditer(r"Solving for (\w+), Initial residual = ("+NUMBER+r"), Final residual = ("+NUMBER+r")", log):
        residuals[match[1]] = {"initial": float(match[2]), "final": float(match[3])}
    if not all(name in residuals for name in ("p","Ux","Uy","Uz","k","omega")):
        raise ValueError("missing solver residual evidence")
    summary = {"case": root.name, "configuration": config, "mean_wrench_SI": means,
               "std_wrench_SI": deviations, "half_window_drift_SI": drift,
               "coefficients_body": coefficients, "max_flow_speed_mps": max_speed,
               "last_residuals": residuals, "iteration_count": len(loads),
               "wall_s": receipt["wall_s"], "peak_child_rss_KiB": receipt["peak_child_rss_KiB"],
               "numerical_status": "finite_fixed_budget_result; convergence_not_admitted",
               "scientific_state": "unvalidated"}
    return summary, (centers,velocity,pressure,kinetic,omega), loads


def collect_cfd(root, out):
    root, out = Path(root), Path(out)
    summaries = []
    config = {"platform": PLATFORM, "solver": "OpenFOAM1912-simpleFoam-kOmegaSST",
              "cases": [r[0] for r in cases()], "geometry": "original_no_wheel_rectangular_bluff_body",
              "coordinate_frame": "body_X_forward_Y_left_Z_up", "provenance": "assumed"}
    with Package(out, "C-aerodynamics", config) as pkg:
        pkg.json("sources.json", {"geometry": "original generated multiblock rectangular body",
                 "solver": "Ubuntu official openfoam=1912.200626-1 GPL-3+",
                 "parameters": "assumed", "calibration_set": None, "independent_holdout": None,
                 "existing_PIV": "not used as 3D validation; different identity and fixed plane"})
        pkg.json("schema.json", {"cell_columns": ["x_m","y_m","z_m","Ux_mps","Uy_mps","Uz_mps","p_gauge_Pa","k_m2ps2","omega_1ps"],
                 "load_columns": ["iteration","Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm"],
                 "wrench_reference_m": [0,0,.55], "frame": "body_X_forward_Y_left_Z_up",
                 "load_owner": "OpenFOAM body patch integral only; no dynamics application",
                 "pressure_conversion": "kinematic p multiplied by rho=1.225",
                 "coefficient_order": ["Cx","Cy","Cz","CMx","CMy","CMz"]})
        for name,*unused in cases():
            summary, fields, loads = collect_case(root/name)
            summaries.append(summary)
            shutil.copytree(root/name, pkg.root/"raw"/name)
            centers,velocities,pressures,ks,omegas = fields
            pkg.csv("data/"+name+"-cells.csv", ["x_m","y_m","z_m","Ux_mps","Uy_mps","Uz_mps","p_gauge_Pa","k_m2ps2","omega_1ps"],
                    ([*c,*v,p*1.225,k,w] for c,v,p,k,w in zip(centers,velocities,pressures,ks,omegas)))
            pkg.csv("data/"+name+"-loads.csv", ["iteration","Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm"], loads)
        by_name = {s["case"]: s for s in summaries}
        anchor = [by_name[f"H1.2-V20-B5-h0.15-m{factor:g}"] for factor in (1.,1.5,2.)]
        a,b = anchor[-2]["coefficients_body"], anchor[-1]["coefficients_body"]
        differences = [abs(x-y)/max(abs(y),1.) for x,y in zip(a,b)]
        iteration = {"method": "grid refinement; same inputs and solver settings; no fitting",
                     "levels": [{"case": s["case"],"cells": s["configuration"]["cells"],
                                 "coefficients": s["coefficients_body"]} for s in anchor],
                     "last_two_normalized_difference": differences, "normalization_scale": 1.,
                     "within_two_percent_with_declared_scale": all(d <= .02 for d in differences),
                     "formal_CFD_gate": "not_admitted; no independent method or standard benchmark evidence"}
        pkg.json("iteration-log.json", iteration)
        pkg.csv("data/aero-map-unvalidated.csv", ["case","speed_mps","beta_deg","ride_height_m","body_height_m","mesh_factor",
                    "Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm","Cx","Cy","Cz","CMx","CMy","CMz"],
                ([s["case"],*[s["configuration"][key] for key in
                    ("speed_mps","beta_deg","ride_height_m","body_height_m","mesh_factor")],
                  *s["mean_wrench_SI"],*s["coefficients_body"]] for s in summaries))
        result = {"execution": "complete", "science": "unvalidated", "cases": summaries,
                  "conditions": 16, "grid_anchor_extra_levels": 2, "application_import": "not_integrated",
                  "grid_study": iteration, "independent_reference": "missing",
                  "full_target_gaps": ["wheels/detail/cooling geometry", "independent benchmark", "full-wrench dynamics consumer"]}
        pkg.text("README.md", "# C: actually solved three-dimensional RANS fields\n\n"
                 "16 operating/configuration conditions plus two grid-study levels.\n"
                 "Original rectangular body, stationary ground, no wheels, fixed roll/pitch.\n"
                 "Raw OpenFOAM fields/logs/receipts plus cell-center CSV and all six loads retained.\n"
                 "1000 SIMPLE iterations are not physical transient time or proof of convergence.\n"
                 "All results unvalidated; numerical diagnostics cannot close scientific gates.\n"
                 "Full wrench is deliberately NOT passed to the planar-only AeroMap consumer.\n")
        pkg.finish(result)
    return result


def generate_cfd(out):
    out = Path(out)
    root = out.with_name(out.name+"-cases")
    prepare_cases(root)
    run_cases(root)
    return collect_cfd(root,out)
