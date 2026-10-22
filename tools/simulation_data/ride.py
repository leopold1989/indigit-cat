"""Explicit assumed tire law and small-angle seven-DOF incremental ride model."""
import math
from .common import Package, PLATFORM, finite, rk4_step

CORNERS = ((1.3, .8), (1.3, -.8), (-1.3, .8), (-1.3, -.8))
NAMES = ("FL", "FR", "RL", "RR")


def tire_force(fz, kappa, alpha, mu0=.9, camber=0):
    finite([fz, kappa, alpha, mu0, camber])
    if not (0 <= fz <= 6000 and abs(kappa) <= .2 and abs(alpha) <= .15
            and mu0 in (.9, 1.05) and camber == 0):
        raise ValueError("outside assumed tire domain")
    if fz == 0:
        return 0., 0., 0.
    ratio = fz/4000.
    capacity = mu0*ratio**(-.1)*fz
    qx = 80000.*ratio**.9*kappa
    qy = -60000.*ratio**.9*math.tan(alpha)
    norm = math.hypot(qx, qy)
    if norm == 0:
        return 0., 0., 0.
    saturation = capacity*math.tanh(norm/capacity)/norm
    fx, fy = qx*saturation, qy*saturation
    trail = .04*math.exp(-norm/capacity)
    return fx, fy, -trail*fy


def pulse(t, start, duration, amplitude):
    if t <= start or t >= start+duration:
        return 0., 0.
    angle = math.pi*(t-start)/duration
    return amplitude*math.sin(angle)**2, amplitude*math.pi/duration*math.sin(2*angle)


def forcing(t, scenario):
    roads, road_rates = [0.]*4, [0.]*4
    ax = ay = 0.
    if scenario == "accel":
        ax = pulse(t, 1., 4., 2.)[0]
    elif scenario == "lateral":
        ay = pulse(t, 1., 4., 2.)[0]
    elif scenario == "bump":
        roads[0], road_rates[0] = pulse(t, 1., .4, .015)
        roads[2], road_rates[2] = pulse(t, 1.26, .4, .015)
    elif scenario != "static":
        raise ValueError("unknown ride scenario")
    return roads, road_rates, ax, ay


def observe(t, state, scenario, stiffness_scale):
    finite([t, stiffness_scale, *state])
    if len(state) != 16 or stiffness_scale not in (1., 1.3):
        raise ValueError("unsupported ride state/configuration")
    q, v = state[:7], state[7:14]
    roads, rates, ax, ay = forcing(t, scenario)
    k, c, kt = 30000.*stiffness_scale, 2000.*stiffness_scale, 200000.
    travel = [q[0]+y*q[1]-x*q[2]-q[3+i] for i, (x,y) in enumerate(CORNERS)]
    relative_v = [v[0]+y*v[1]-x*v[2]-v[3+i] for i, (x,y) in enumerate(CORNERS)]
    spring = [-k*d-c*dv for d, dv in zip(travel, relative_v)]
    tire = [kt*(r-q[3+i]) for i,r in enumerate(roads)]
    loads = [400.*PLATFORM["g_mps2"]+f for f in tire]
    if min(loads) <= 0 or max(map(abs, travel)) > .12 or max(abs(q[1]), abs(q[2])) > .15:
        raise ValueError("ride out of contact/travel/small-angle domain")
    energy = (.5*1440.*v[0]**2+.5*650.*v[1]**2+.5*2400.*v[2]**2 +
              .5*40.*sum(s*s for s in v[3:]) + .5*k*sum(d*d for d in travel) +
              .5*kt*sum((q[3+i]-r)**2 for i,r in enumerate(roads)))
    return {"travel_m": travel, "relative_v_mps": relative_v, "spring_N": spring,
            "tire_increment_N": tire, "loads_N": loads, "energy_J": energy,
            "roads_m": roads, "road_rates_mps": rates, "ax_mps2": ax, "ay_mps2": ay,
            "Mx_Nm": 1440.*.55*ay, "My_Nm": -1440.*.55*ax,
            "dissipation_W": c*sum(d*d for d in relative_v)}


def ride_rhs(t, state, scenario, stiffness_scale):
    o = observe(t, state, scenario, stiffness_scale)
    spring, tire, v = o["spring_N"], o["tire_increment_N"], state[7:14]
    accelerations = [sum(spring)/1440.,
                    (sum(y*s for (x,y),s in zip(CORNERS,spring))+o["Mx_Nm"])/650.,
                    (sum(-x*s for (x,y),s in zip(CORNERS,spring))+o["My_Nm"])/2400.]
    accelerations += [(a-b)/40. for a,b in zip(tire,spring)]
    work = sum(f*r for f,r in zip(tire,o["road_rates_mps"]))+o["Mx_Nm"]*v[1]+o["My_Nm"]*v[2]
    return [*v, *accelerations, work, o["dissipation_W"]]


def simulate_ride(scenario, scale, h):
    if h not in (.004, .002, .001):
        raise ValueError("unsupported ride step")
    state = [0.]*16
    rows, poses = [], []
    maxima = [0.]*3
    max_balance = 0.
    min_load = math.inf
    stride, steps = round(.02/h), round(12./h)
    for n in range(steps+1):
        o = observe(n*h, state, scenario, scale)
        balance = o["energy_J"]+state[15]-state[14]
        max_balance = max(max_balance, abs(balance))
        min_load = min(min_load, *o["loads_N"])
        maxima = [max(old, abs(now)) for old,now in zip(maxima,state[:3])]
        if n % stride == 0:
            rows.append([n*h, *state[:14], *o["loads_N"], *o["travel_m"],
                         *o["relative_v_mps"], *o["roads_m"], o["ax_mps2"], o["ay_mps2"],
                         o["energy_J"], state[14], state[15], balance])
            poses.append(state[:3])
        if n < steps:
            state = rk4_step(lambda t,y: ride_rhs(t,y,scenario,scale), n*h, state, h)
    return rows, {"h_s": h, "steps": steps, "peak_abs_pose": maxima,
                  "min_wheel_load_N": min_load, "max_energy_balance_error_J": max_balance,
                  "final_external_work_J": state[14], "final_dissipation_J": state[15],
                  "normalized_energy_balance": max_balance/max(abs(state[14]), 1.)}, poses


def generate_ride(out):
    config = {"platform": PLATFORM, "spring_Npm": 30000., "damper_Nspm": 2000.,
              "tire_vertical_Npm": 200000., "scales": [1., 1.3], "mu0": [.9, 1.05],
              "Fz_N": [1000., 2000., 4000., 6000.], "step_sizes_s": [.004, .002, .001],
              "duration_s": 12., "output_period_s": .02, "provenance": "assumed",
              "model": "seven-DOF-equilibrium-increment-small-angle-1"}
    columns = ["time_s", "heave_m", "roll_rad", "pitch_rad"]
    columns += [f"u_{n}_m" for n in NAMES]
    columns += ["heave_rate_mps", "roll_rate_radps", "pitch_rate_radps"]
    columns += [f"u_rate_{n}_mps" for n in NAMES]
    for quantity, unit in (("Fz","N"), ("travel","m"), ("travel_rate","mps"), ("road","m")):
        columns += [f"{quantity}_{n}_{unit}" for n in NAMES]
    columns += ["ax_input_mps2", "ay_input_mps2", "incremental_energy_J",
                "external_work_J", "damper_loss_J", "energy_balance_error_J"]
    summary = {"execution": "complete", "science": "unvalidated", "cases": [],
               "independent_reference": "missing", "application_import": "not_integrated",
               "full_target_gaps": ["measured tire parameters", "hardpoint geometry", "coupled planar/contact dynamics"]}
    with Package(out, "B-tires-ride", config) as pkg:
        pkg.json("sources.json", {"parameters": "assumed; no manufacturer identification",
                 "method_context": "https://api.chrono.projectchrono.org/wheeled_tire.html",
                 "method": "original explicit DES-028 equations, not Chrono implementation",
                 "calibration_set": None, "independent_holdout": None})
        pkg.json("schema.json", {"timeseries_columns": columns, "wheel_order": NAMES,
                 "frame": "body_x_forward_y_left_z_up", "positions_m": CORNERS,
                 "tire_wrench_reference": "each contact patch; Mz about Z, N m",
                 "spring_owner": "sprung/unsprung equal-and-opposite pair",
                 "moment_reference": "CG; external acceleration moment applied once",
                 "energy": "static-equilibrium incremental energy, not full vehicle energy"})
        tire_rows = []
        for mu in (.9, 1.05):
            for load in (1000., 2000., 4000., 6000.):
                for j in range(-10, 11):
                    for k in range(-5, 6):
                        slip, angle = j/50., k*.03
                        tire_rows.append([mu, load, slip, angle, 0., *tire_force(load, slip, angle, mu)])
        summary["tire_rows"] = pkg.csv("data/tire-map.csv",
            ["mu0", "Fz_N", "slip_ratio", "slip_angle_rad", "camber_rad", "Fx_N", "Fy_N", "Mz_Nm"], tire_rows)
        iterations = []
        for scale in (1., 1.3):
            for scenario in ("static", "accel", "lateral", "bump"):
                case, levels, histories = f"scale{scale:g}-{scenario}", [], []
                for h in (.004, .002, .001):
                    rows, metric, poses = simulate_ride(scenario, scale, h)
                    levels.append(metric)
                    histories.append(poses)
                    pkg.csv(f"data/{case}-h{h:g}.csv", columns, rows)
                # Scales fixed before looking at results: 0.01m, 0.01rad, 0.01rad.
                diff = max(abs(a-b)/max(abs(b), .01)
                           for coarse,fine in zip(histories[-2], histories[-1])
                           for a,b in zip(coarse,fine))
                summary["cases"].append({"case": case, "levels": levels, "published_h_s": .001,
                    "waveform_last_two_difference": diff, "within_one_percent": diff <= .01})
                iterations.append({"case": case, "change": "halve step; physics unchanged",
                    "selected_s": .001, "normalized_pose_waveform_difference": diff,
                    "physical_scales": [.01, .01, .01], "not_measured_accuracy": True})
        pkg.json("iteration-log.json", iterations)
        pkg.text("README.md", "# B: assumed tire and seven-DOF ride data\n\n"
                 "Actual offline computations, not real tire/suspension measurements.\n"
                 "Tire curves and seven-DOF ride are separate experiments, not a closed-loop vehicle.\n"
                 "Positive body pitch is nose-down; positive roll lifts the left side.\n"
                 "All input parameters assumed. No camber, hardpoint constraints or contact loss model.\n"
                 "No C++/Qt import. Three step levels retained; finest is delivery.\n")
        pkg.finish(summary)
    return summary
