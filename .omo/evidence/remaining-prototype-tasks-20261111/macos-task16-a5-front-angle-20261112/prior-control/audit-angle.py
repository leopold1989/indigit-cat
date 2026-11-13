"""Check timestamp identity, ULPs, and internal step alignment in the previous A5."""
import csv
import json
import math
from pathlib import Path
from sys import argv

old, out = map(Path, argv[1:])
levels = ("h", "h2", "h4")
samples = {}
for label in levels:
    with (old / f"{label}.csv").open(newline="") as stream:
        samples[label] = list(csv.DictReader(stream))
grids = {label: [r["time_s"] for r in samples[label]] for label in levels}
assert grids["h"] == grids["h2"] == grids["h4"]
with (old / "actual-step-history.csv").open(newline="") as stream:
    trace = list(csv.DictReader(stream))
steps = {}
for level in levels:
    trial = [r for r in trace if r["level"] == level and r["public_step"] == "2"]
    accepted = [r for r in trial if r["decision"] == "accepted"]
    assert float(accepted[0]["start_s"]) == .004 and float(accepted[-1]["time_s"]) == .008
    assert all(a["time_s"] == b["start_s"] for a, b in zip(accepted, accepted[1:]))
    steps[level] = {
        "accepted":len(accepted), "rejected":len(trial)-len(accepted),
        "internal_endpoints_s":[float(r["time_s"]) for r in accepted],
        "step_sizes_s":[float(r["h_s"]) for r in accepted]}
pairs = {}
for left, right in zip(levels, levels[1:]):
    stats = {}
    for side in ("fl", "fr"):
        key = f"wheel_angle_{side}_rad"
        a,b = max(zip(samples[left],samples[right],strict=True),key=lambda p:abs(float(p[0][key])-float(p[1][key])))
        x,y = float(a[key]),float(b[key])
        stats[side] = {"time_s":float(a["time_s"]), "signed_rad":x-y,
                      "value_ulps":abs(x-y)/math.ulp(max(abs(x),abs(y))),
                      "relative_to_32ulp_1rad":abs(x-y)/(32*math.ulp(1.))}
    shared = set(steps[left]["internal_endpoints_s"]) & set(steps[right]["internal_endpoints_s"])
    pairs[f"{left}:{right}"] = {"angles":stats, "exactly_shared_internal_endpoints_s":sorted(shared)}
out.write_text(json.dumps({"grids":grids,"steps_to_8ms":steps,"pairs":pairs},indent=2)+"\n")
