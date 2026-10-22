"""EPA-derived EDU maps and an explicit assumed longitudinal experiment."""
from bisect import bisect_right
import math
from pathlib import Path
import re
import zipfile

from .common import Package, PLATFORM, digest, finite, rk4_step

EPA_SHA256 = "49ce63e6cd0faed7e47456984b16c930558be37d632244b181c0121a156a236c"
EPA_MEMBER = "7- emachine_generic_IPM_150kW_EDU.m"
EPA_URL = "https://www.epa.gov/system/files/other-files/2023-04/Generic-IPM-150kW-EDU-ALPHA-Map-Package-Dated-04-06-23.zip"
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"


def parse_epa_text(text):
    """Read a fixed data grammar; no eval, MATLAB or arbitrary expressions."""
    def assignment(key, matrix=False):
        rhs = r"\[([^\]]+)\]" if matrix else "(" + NUMBER + ")"
        matches = re.findall(r"^" + re.escape(key) + r"\s*=\s*" + rhs + r"\s*;", text, re.M)
        if len(matches) != 1:
            raise ValueError("missing, duplicate or nonnumeric assignment: " + key)
        if not matrix:
            return float(matches[0])
        rows = []
        for row in matches[0].split(";"):
            if not row.strip():
                continue
            if re.sub(NUMBER, "", row).strip():
                raise ValueError("nonliteral matrix data")
            values = [float(v) for v in re.findall(NUMBER, row)]
            finite(values)
            rows.append(values)
        return rows
    base = "mg.electric_power_W"
    limits = "mg.positive_torque_limit_Nm"
    model = {"speed": assignment(base+".axis_1.breakpoints", True)[0],
             "torque": assignment(base+".axis_2.breakpoints", True)[0],
             "power": assignment(base+".table", True),
             "limit_speed": assignment(limits+".axis_1.breakpoints", True)[0],
             "positive": assignment(limits+".table", True)[0],
             "negative": assignment("mg.negative_torque_limit_Nm.table", True)[0],
             "ratio": assignment("mg.gear.ratio")}
    if assignment("mg.gear.efficiency_norm") != 1. or model["ratio"] != 9.5:
        raise ValueError("unsupported EDU gearing")
    if assignment(limits+".axis_2.breakpoints") != 350.:
        raise ValueError("unsupported voltage")
    validate_map(model)
    return model


def load_epa(path):
    path = Path(path)
    if path.stat().st_size > 4*1024*1024 or digest(path) != EPA_SHA256:
        raise ValueError("EPA ZIP size/hash mismatch")
    with zipfile.ZipFile(path) as archive:
        members = [item for item in archive.infolist() if item.filename == EPA_MEMBER]
        if len(members) != 1 or members[0].file_size > 128*1024:
            raise ValueError("EPA member count/size mismatch")
        text = archive.read(members[0]).decode("utf-8")
    return parse_epa_text(text)


def validate_map(model):
    for key in ("speed", "torque", "limit_speed"):
        values = model[key]
        finite(values)
        if len(values) < 2 or any(b <= a for a, b in zip(values, values[1:])):
            raise ValueError("nonmonotone axis")
    if len(model["power"]) != len(model["speed"]):
        raise ValueError("power rows mismatch")
    for row in model["power"]:
        finite(row)
        if len(row) != len(model["torque"]):
            raise ValueError("power columns mismatch")
    for key in ("positive", "negative"):
        finite(model[key])
        if len(model[key]) != len(model["limit_speed"]):
            raise ValueError("envelope length mismatch")


def bracket(axis, value):
    if not axis[0] <= value <= axis[-1]:
        raise ValueError("outside map axis")
    i = min(max(bisect_right(axis, value)-1, 0), len(axis)-2)
    return i, (value-axis[i])/(axis[i+1]-axis[i])


def interpolate(axis, values, value):
    i, f = bracket(axis, value)
    return values[i]*(1-f)+values[i+1]*f


def envelope(model, omega):
    low = max(model["torque"][0], interpolate(model["limit_speed"], model["negative"], omega))
    high = min(model["torque"][-1], interpolate(model["limit_speed"], model["positive"], omega))
    return low, high


def power_point(model, omega, torque, loss_scale=1.):
    finite([omega, torque, loss_scale])
    validate_map(model)
    if not 0 < loss_scale <= 2:
        raise ValueError("loss scale outside exploratory range")
    low, high = envelope(model, omega)
    if not low <= torque <= high:
        raise ValueError("outside torque envelope")
    i, u = bracket(model["speed"], omega)
    j, v = bracket(model["torque"], torque)
    p = model["power"]
    dc = ((1-u)*((1-v)*p[i][j]+v*p[i][j+1]) +
          u*((1-v)*p[i+1][j]+v*p[i+1][j+1]))
    mechanical = omega*torque
    loss = (dc-mechanical)*loss_scale
    if loss < 0:
        raise ValueError("negative EDU loss")
    dc = mechanical+loss
    efficiency = None
    if mechanical > 0:
        efficiency = mechanical/dc
    elif mechanical < 0 and dc < 0:
        efficiency = dc/mechanical
    return {"mechanical_W": mechanical, "dc_W": dc, "loss_W": loss,
            "efficiency": efficiency}


def simulate(model, request, loss_scale, h, duration=12.):
    finite([request, loss_scale, h, duration])
    if request not in (.25, .6, 1.) or h not in (.02, .01, .005) or duration != 12.:
        raise ValueError("unsupported frozen experiment")
    mass, radius, ratio = PLATFORM["mass_kg"], PLATFORM["radius_m"], model["ratio"]

    def point(velocity):
        omega = velocity/radius*ratio
        _, limit = envelope(model, omega)
        torque = request*limit
        power = power_point(model, omega, torque, loss_scale)
        force = torque*ratio/radius
        resistance = mass*PLATFORM["g_mps2"]*.012+.5*1.225*.72*velocity**2
        return omega, torque, power, force, resistance

    def rhs(t, state):
        v = state[0]
        _, _, p, f, r = point(v)
        return [(f-r)/mass, v, p["dc_W"], f*v, r*v, p["loss_W"]]

    state = [5., 0., 0., 0., 0., 0.]
    rows = []
    stride = round(.02/h)
    steps = round(duration/h)
    max_balance = 0.
    for n in range(steps+1):
        balance = state[2]-(.5*mass*(state[0]**2-25)+state[4]+state[5])
        max_balance = max(max_balance, abs(balance))
        if n % stride == 0:
            omega, torque, p, f, r = point(state[0])
            rows.append([n*h, *state, omega, torque, torque*ratio, f, r,
                         (f-r)/mass, p["dc_W"], p["loss_W"], balance])
        if n < steps:
            state = rk4_step(rhs, n*h, state, h)
    return rows, {"h_s": h, "steps": steps, "final_speed_mps": state[0],
                  "distance_m": state[1], "dc_energy_J": state[2],
                  "max_energy_balance_error_J": max_balance,
                  "normalized_energy_balance": max_balance/max(abs(state[2]), 1.)}


def generate_powertrain(source, out):
    model = load_epa(source)
    config = {"platform": PLATFORM, "voltage_V": 350, "gear_ratio": 9.5,
              "rolling_coefficient": .012, "CdA_m2": .72, "rho_kgpm3": 1.225,
              "loss_scales": [1., .85], "requests": [.25, .6, 1.],
              "step_sizes_s": [.02, .01, .005], "duration_s": 12.,
              "output_period_s": .02, "model": "rigid-RWD-no-slip-fixed-mass-1"}
    columns = ["time_s", "speed_mps", "distance_m", "dc_energy_J", "wheel_work_J",
               "road_loss_J", "edu_loss_J", "shaft_radps", "shaft_torque_Nm",
               "wheel_torque_Nm", "traction_N", "resistance_N", "acceleration_mps2",
               "dc_power_W", "edu_loss_W", "energy_balance_error_J"]
    summary = {"execution": "complete", "science": "unvalidated", "cases": [],
               "independent_reference": "missing", "application_import": "not_integrated",
               "full_target_gaps": ["combustion map", "battery SOC/temperature", "independent measurements"]}
    with Package(out, "A-powertrain", config) as pkg:
        pkg.json("sources.json", {"EPA": {"url": EPA_URL, "sha256": EPA_SHA256,
                 "member": EPA_MEMBER, "version": "2023-04", "provenance": "estimated",
                 "citation": "US EPA NVFEL NCAT. Generic IPM 150kW EDU ALPHA Map Package, 2023-04.",
                 "redistribution": "not established; source and derived maps local only"},
                 "other_parameters": "assumed", "calibration_set": None, "independent_holdout": None})
        pkg.json("schema.json", {"timeseries_columns": columns, "nullable": ["efficiency"],
                 "frame": "body_x_forward_y_left_z_up", "force_owner": "longitudinal offline ODE only",
                 "traction_point_m_from_CG": [-1.3, 0, -.55], "aero_point_m_from_CG": [0, 0, 0],
                 "rolling_point": "ground contact resultant", "energy_boundary": "DC link to road; no battery/wall model"})
        pkg.json("epa-map.json", model)
        grid = []
        for scale in (1., .85):
            for rpm in range(0, 15001, 250):
                omega = min(rpm*math.pi/30, model["limit_speed"][-1], model["speed"][-1])
                low, high = envelope(model, omega)
                for index in range(-10, 11):
                    fraction = index/10
                    torque = fraction*(high if fraction >= 0 else -low)
                    p = power_point(model, omega, torque, scale)
                    grid.append([scale, rpm, omega, fraction, torque, p["mechanical_W"],
                                 p["dc_W"], p["loss_W"], p["efficiency"]])
        summary["map_rows"] = pkg.csv("data/power-map.csv", ["loss_scale", "rpm", "omega_radps",
            "request_fraction", "torque_Nm", "mechanical_W", "dc_W", "loss_W", "efficiency"], grid)
        iterations = []
        for scale in (1., .85):
            for request in (.25, .6, 1.):
                case = f"loss{scale:g}-request{request:g}"
                levels = []
                for h in (.02, .01, .005):
                    rows, metrics = simulate(model, request, scale, h)
                    levels.append(metrics)
                    pkg.csv(f"data/{case}-h{h:g}.csv", columns, rows)
                difference = abs(levels[-1]["final_speed_mps"]-levels[-2]["final_speed_mps"])/max(abs(levels[-1]["final_speed_mps"]), 1.)
                summary["cases"].append({"case": case, "published_h_s": .005,
                    "refinement_speed_difference": difference, "within_one_percent": difference <= .01,
                    "levels": levels})
                iterations.append({"case": case, "change": "halve numerical step, physics unchanged",
                    "candidate_steps_s": [.02, .01, .005], "selected_s": .005,
                    "metric": "final-speed normalized last-two-level difference", "value": difference,
                    "not_a_scientific_improvement_claim": True})
        pkg.json("iteration-log.json", iterations)
        pkg.text("README.md", "# A: EPA-derived exploratory electric powertrain\n\n"
                 "Actual map interpolation and longitudinal ODE results, not new measurements.\n"
                 "EPA EDU already includes gearing losses. Loss scale .85 is an assumed intervention.\n"
                 "All three time-step levels retained; finest level is the delivery. No real-car validation.\n"
                 "Missing: fuel/thermal/SOC model and C++/Qt import. Third-party derivatives local only.\n")
        pkg.finish(summary)
    return summary
