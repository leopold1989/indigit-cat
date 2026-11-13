"""Classify exact constants, active roundoff and pointwise differences."""
import csv
import json
import math
from pathlib import Path
from sys import argv

d, out = map(Path, argv[1:])
levels = []
for label in ("h", "h2", "h4"):
    with (d/f"{label}.csv").open(newline="") as stream:
        levels.append(list(csv.DictReader(stream)))
assert all(len(x) == len(levels[0]) for x in levels)
assert all(x["time_s"] == y["time_s"] == z["time_s"] for x,y,z in zip(*levels,strict=True))
diagnostic = {"public_step","time_s","snapshot_sha256","mechanical_residual_J","energy_total_J",
              "energy_anchor_J","c_fl_m","c_fr_m","c_rl_m","c_rr_m","temperature_rise_K"}
classification = {}
for key in levels[0][0].keys()-diagnostic:
    values = [[float(row[key]) for row in level] for level in levels]
    assert all(math.isfinite(x) for col in values for x in col)
    assert values[0][0] == values[1][0] == values[2][0],key
    extent = max(max(col)-min(col) for col in values)
    pairs = []
    for i,(x,y,z) in enumerate(zip(*values,strict=True)):
        q = 32*math.ulp(max(abs(x),abs(y),abs(z),1.))
        if key == "mechanical_delta_energy_J":
            q = max(q,32*max(math.ulp(float(levels[j][i][k]))
                              for j in range(3) for k in ("energy_total_J","energy_anchor_J")))
        if key.startswith("normal_"):
            q = max(q,4*200000*math.ulp(1.))
        pairs.append((float(levels[0][i]["time_s"]),x-y,y-z,q))
    p12,p23 = [max(pairs,key=lambda r: abs(r[j])) for j in (1,2)]
    a,b = abs(p12[1]),abs(p23[2])
    if extent == 0:
        kind = "exact_constant"
    elif all(abs(x)<=q and abs(y)<=q for _,x,y,q in pairs):
        kind = "varying_both_pairs_at_floor"
    elif a<=p12[3] or b<=p23[3]:
        kind = "varying_one_pair_at_floor"
    elif b>=a:
        kind = "resolved_maximum_does_not_shrink"
    else:
        kind = "resolved_decreasing_maxima"
    classification[key] = {
        "class":kind,"max_time_span":extent,"coarse_mid_max":a,"mid_fine_max":b,
        "coarse_mid_max_time_s":p12[0],"mid_fine_max_time_s":p23[0],
        "coarse_mid_max_over_floor":a/p12[3],"mid_fine_max_over_floor":b/p23[3],
        "pointwise_increase_s":[t for t,x,y,q in pairs if abs(y)>abs(x)],
        "pointwise_increase_above_floor_s":[t for t,x,y,q in pairs if abs(y)-abs(x)>q],
        "resolved_sign_reversal_s":[t for t,x,y,q in pairs if abs(x)>q and abs(y)>q and x*y<0],
        "pairs":[{"time_s":t,"coarse_minus_mid":x,"mid_minus_fine":y,"screen":q} for t,x,y,q in pairs],
    }
assert len(classification)==54
out.write_text(json.dumps(dict(sorted(classification.items())),indent=2)+"\n")
