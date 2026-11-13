"""Check the seven requested channels using predeclared diagnostic floors."""
import csv
import json
import math
from pathlib import Path
from sys import argv

root, prior_file = map(Path, argv[1:])
prior = json.loads(prior_file.read_text())["findings"]
levels = []
for level in ("h", "h2", "h4"):
    with (root / f"{level}.csv").open(newline="") as stream:
        levels.append(list(csv.DictReader(stream)))
targets = (*prior, "soc", "temperature_K", "wheel_angle_fl_rad", "wheel_angle_fr_rad")
result = {}
for component in targets:
    rows = []
    for a, b, c in zip(*levels, strict=True):
        assert a["time_s"] == b["time_s"] == c["time_s"]
        v = [float(r[component]) for r in (a, b, c)]
        upstream = 2 * max((r["absolute_difference"] for r in prior.get(component, [])), default=0.)
        if component.startswith("normal_"):
            upstream = max(upstream, 4 * 200_000 * math.ulp(1.))
        if component == "mechanical_delta_energy_J":
            upstream = max(upstream, 32 * max(math.ulp(float(r[k])) for r in (a,b,c)
                                               for k in ("energy_total_J","energy_anchor_J")))
        d12, d23 = v[0]-v[1], v[1]-v[2]
        f12 = max(upstream, 32*math.ulp(max(abs(v[0]),abs(v[1]),1.)))
        f23 = max(upstream, 32*math.ulp(max(abs(v[1]),abs(v[2]),1.)))
        rows.append({"time_s":float(a["time_s"]), "coarse_minus_mid":d12,"mid_minus_fine":d23,
                     "coarse_mid_floor":f12,"mid_fine_floor":f23})
    coarse = max(rows, key=lambda r: abs(r["coarse_minus_mid"]))
    fine = max(rows, key=lambda r: abs(r["mid_minus_fine"]))
    a, b = abs(coarse["coarse_minus_mid"]), abs(fine["mid_minus_fine"])
    result[component] = {"coarse_mid_max":a,"mid_fine_max":b,"coarse_max_time_s":coarse["time_s"],
                         "fine_max_time_s":fine["time_s"],"fine_max_over_floor":b/fine["mid_fine_floor"],
                         "both_resolved_and_decreasing":a>coarse["coarse_mid_floor"] and b>fine["mid_fine_floor"] and a>b,
                         "resolved_sign_reversal_s":[r["time_s"] for r in rows if abs(r["coarse_minus_mid"])>r["coarse_mid_floor"] and abs(r["mid_minus_fine"])>r["mid_fine_floor"] and r["coarse_minus_mid"]*r["mid_minus_fine"]<0],
                         "pointwise_fine_larger_s":[r["time_s"] for r in rows if abs(r["mid_minus_fine"])>abs(r["coarse_minus_mid"])],
                         "samples":rows}
(root/"target-signal.json").write_text(json.dumps(result, indent=2)+"\n")
